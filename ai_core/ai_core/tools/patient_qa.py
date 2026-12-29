"""Hỏi đáp của bệnh nhân giới hạn ở kế hoạch đã được bác sĩ phê duyệt.

Câu hỏi có dấu hiệu cảnh báo (red-flag) → luôn trả lời khuyên khám sớm trước mọi thứ khác (S3), kể cả khi
chưa có kế hoạch; không bao giờ trả lời bằng lịch tầm soát định kỳ."""

from __future__ import annotations

import json
import logging
import re

from langchain_core.messages import HumanMessage, SystemMessage
from pydantic import BaseModel, Field

from ai_core import langfuse_tracing
from ai_core.guardrails.disclaimer import DISCLAIMER_VI
from ai_core.guardrails.safety import (
    SOFT_NUMBER,
    is_out_of_scope_request,
    trim_output,
    ungrounded_numbers,
    unsafe_output,
)
from ai_core.observability import error_attrs, measure_llm, new_trace_id
from ai_core.prompts import PATIENT_QA_PROMPT, PATIENT_QA_SYSTEM_PROMPT
from ai_core.schemas import QuestionAnswer, ScreeningPlan, Source
from ai_core.text import fold
from ai_core.tools import care_guide
from ai_core.tools.red_flag_detector import detect_red_flags, urgent_guidance
from ai_core.usage import with_llm_usage

logger = logging.getLogger(__name__)

NO_ANSWER = "Chưa đủ thông tin trong kế hoạch đã duyệt để trả lời câu hỏi này. Vui lòng trao đổi với bác sĩ."
_SYMPTOM_QUESTION = re.compile(r"trieu chung|chay mau|khoi u|u cuc|dau (o|vung)|\btoi (bi|mac|dang)\b")


class AnswerDraft(BaseModel):
    answer: str
    source_ids: list[str] = Field(default_factory=list)
    insufficient_evidence: bool = False


def needs_clinical_review(question: str) -> bool:
    return is_out_of_scope_request(question) or bool(_SYMPTOM_QUESTION.search(fold(question)))


def _fallback(trace_id: str, reason: str, message: str = NO_ANSWER, **detail: str | int) -> QuestionAnswer:
    """Câu trả lời an toàn khi không dùng được LLM; trace ghi rõ vì sao (để biết cần sửa gì)."""
    generator = "template_fallback" if reason in _LLM_REASONS else "template"
    status = "fallback" if reason in _LLM_REASONS else "ok"
    return QuestionAnswer(
        answer=message,
        disclaimer=DISCLAIMER_VI,
        trace_id=trace_id,
        insufficient_evidence=True,
        trace_events=[{"node": "respond", "status": status, "generator": generator, "guard": reason, **detail}],
    )


# Lý do thuộc về bước LLM (cần cải thiện agent) — khác với từ chối có chủ đích (ngoài phạm vi, chưa có kế hoạch).
_LLM_REASONS = frozenset({
    "llm_error", "insufficient_evidence", "uncited", "empty", "ungrounded_number",
    "foreign_script", "diagnosis_language", "treatment_advice", "out_of_scope",
})


@with_llm_usage
def answer_question(question: str, plan: ScreeningPlan | None, use_llm: bool = True) -> QuestionAnswer:
    trace_id = new_trace_id("qa")
    with langfuse_tracing.run("patient_qa", trace_id, input_text=question) as lf_run, measure_llm() as llm_ms:
        answer = _answer(question, plan, use_llm, trace_id)
        if llm_ms and answer.trace_events:
            answer.trace_events[-1]["llm_ms"] = round(sum(llm_ms))
        lf_run.finish(answer.trace_events, answer.answer)
    return answer


def _answer(question: str, plan: ScreeningPlan | None, use_llm: bool, trace_id: str) -> QuestionAnswer:
    red_flag = detect_red_flags([], question)
    if red_flag.detected:
        return QuestionAnswer(
            answer=urgent_guidance(red_flag),
            disclaimer=DISCLAIMER_VI,
            trace_id=trace_id,
            insufficient_evidence=True,
            trace_events=[{"node": "input_guard", "status": "ok", "red_flag": True}],
        )
    # "Khám ở đâu, khi nào" không cần kế hoạch: trả lời theo bảng dẫn đường (không chẩn đoán).
    if not is_out_of_scope_request(question) and (care := care_guide.answer(question)) and care.complete:
        return QuestionAnswer(
            answer=care.text,
            disclaimer=DISCLAIMER_VI,
            trace_id=trace_id,
            trace_events=[{"node": "respond", "status": "ok", "generator": "template", "care_topic": care.code}],
        )
    if plan is None:
        return _fallback(trace_id, "no_plan")
    if needs_clinical_review(question):
        return _fallback(trace_id, "input_out_of_scope")
    source_map: dict[str, Source] = {source.doc_id: source for item in plan.items for source in item.sources}
    if not source_map:
        return _fallback(trace_id, "no_sources")
    if not use_llm:
        lines = [f"• {item.method}: chu kỳ {item.interval_months} tháng. {item.rationale}" for item in plan.items]
        return QuestionAnswer(
            answer="Kế hoạch bác sĩ đã duyệt gồm:\n"
            + "\n".join(lines)
            + "\nHãy trao đổi với bác sĩ nếu cần giải thích thêm.",
            sources=list(source_map.values())[:3],
            disclaimer=DISCLAIMER_VI,
            trace_id=trace_id,
            trace_events=[{"node": "respond", "status": "ok", "generator": "template"}],
        )
    plan_json = json.dumps(plan.model_dump(mode="json"), ensure_ascii=False)
    prompt = PATIENT_QA_PROMPT.format(
        question=question,
        plan=plan_json,
        sources=json.dumps([s.model_dump(mode="json") for s in source_map.values()], ensure_ascii=False),
    )
    from ai_core.llm import classify_llm_error, invoke_structured, turn_deadline

    try:
        draft = AnswerDraft.model_validate(
            invoke_structured(
                AnswerDraft,
                [SystemMessage(content=PATIENT_QA_SYSTEM_PROMPT), HumanMessage(content=prompt)],
                turn_deadline(),
            )
        )
    except Exception as exc:  # noqa: BLE001 — không trả lời tự suy đoán khi LLM lỗi
        kind = classify_llm_error(exc)
        logger.warning(
            "patient_qa_unavailable trace_id=%s error_type=%s llm_error_type=%s", trace_id, type(exc).__name__, kind
        )
        return _fallback(trace_id, "llm_error", llm_error_type=kind, **error_attrs(exc))
    citations = [source_map[doc_id] for doc_id in dict.fromkeys(draft.source_ids) if doc_id in source_map]
    evidence = [plan_json, question] + [s.excerpt for s in source_map.values()]
    detail = {"offered": len(source_map), "cited_ids": ",".join(dict.fromkeys(draft.source_ids))[:200]}
    if draft.insufficient_evidence:
        return _fallback(trace_id, "insufficient_evidence", **detail)
    if not draft.answer.strip():
        return _fallback(trace_id, "empty", **detail)
    if problem := unsafe_output(draft.answer):
        return _fallback(trace_id, problem, **detail)
    if not citations:
        return _fallback(trace_id, "uncited", **detail)
    answer, guard = draft.answer.strip(), "pass"
    if bad := ungrounded_numbers(answer, evidence):
        detail["ungrounded"] = ", ".join(bad[:5])
        trimmed = trim_output(
            answer,
            lambda t: unsafe_output(t) or ("ungrounded_number" if ungrounded_numbers(t, evidence) else None),
            SOFT_NUMBER,
        )
        if trimmed is None:
            return _fallback(trace_id, "ungrounded_number", **detail)
        answer, detail["trimmed"] = trimmed
        detail["blocked_by"], guard = "ungrounded_number", "pass_trimmed"
    return QuestionAnswer(
        answer=answer,
        sources=citations,
        disclaimer=DISCLAIMER_VI,
        trace_id=trace_id,
        trace_events=[{"node": "respond", "status": "ok", "generator": "llm", "guard": guard, **detail}],
    )
