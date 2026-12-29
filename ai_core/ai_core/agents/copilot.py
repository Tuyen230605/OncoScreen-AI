"""Clinical Copilot — trợ lý cho bác sĩ, đọc hồ sơ xuyên suốt của bệnh nhân.

LangGraph (build_brief):
    load_record → eligibility → retrieve → draft_brief → draft_plan → END

- Dữ kiện (key_facts) luôn trỏ về RecordEvent.id; fact không truy vết được bị loại (chống bịa).
- Gợi ý theo guideline do eligibility engine sinh, có nguồn; có red-flag thì KHÔNG soạn kế hoạch tầm soát định kỳ.
- Bản nháp kế hoạch không có ngày hẹn; bác sĩ xác nhận ngày, sửa và phê duyệt (HITL) trước khi bệnh nhân thấy.
"""

from __future__ import annotations

import json
import logging
from dataclasses import replace
from datetime import UTC, datetime
from typing import TypedDict

from langchain_core.messages import HumanMessage, SystemMessage
from langgraph.graph import END, StateGraph
from pydantic import BaseModel, Field

from ai_core import langfuse_tracing
from ai_core.config import settings
from ai_core.context import clip_history, select_events
from ai_core.guardrails.disclaimer import COPILOT_DISCLAIMER_VI
from ai_core.guardrails.injection import quarantine_record
from ai_core.guardrails.pii import known_identifiers
from ai_core.guardrails.safety import (
    SOFT_BRIEF,
    SOFT_NUMBER,
    is_out_of_scope_request,
    trim_output,
    ungrounded_numbers,
    unsafe_output,
    validate_plan,
)
from ai_core.llm import GRAPH_RECURSION_LIMIT, turn_deadline
from ai_core.observability import error_attrs, measure_llm, new_trace_id, traced
from ai_core.prompts import COPILOT_BRIEF_PROMPT, COPILOT_QA_PROMPT, COPILOT_SYSTEM_PROMPT
from ai_core.rag.lexical import BM25, tokenize
from ai_core.rag.retriever import gender_filter, retrieve
from ai_core.schemas import (
    BriefFact,
    CancerType,
    ChatTurn,
    ClinicalBrief,
    Gender,
    IntakeProfile,
    PatientRecord,
    PlanItem,
    Provenance,
    QuestionAnswer,
    RedFlag,
    RiskFactor,
    ScreeningPlan,
    ScreeningSuggestion,
    Source,
)
from ai_core.text import relevance_gate
from ai_core.tools import intake as intake_tool
from ai_core.tools.eligibility import LABEL_VI, evaluate
from ai_core.tools.red_flag_detector import codes_from_text, result_for_codes
from ai_core.usage import with_llm_usage
from ai_core.versions import versions

logger = logging.getLogger(__name__)
AGENT = "copilot"
FACT_KINDS = {"consult.summary", "red_flag.detected", "appointment.requested", "encounter.finalized", "reminder.done"}
# Kết luận bác sĩ đã viết (encounter.finalized) là đánh giá lâm sàng, không quét lại thành red-flag mới.
_NO_RED_FLAG_SCAN = {"encounter.finalized"}
_GENDER_VI = {Gender.female: "nữ", Gender.male: "nam", Gender.other: "giới tính khác"}


# Bài giáo dục cho người dân (cách làm/chuẩn bị) không phải bằng chứng lâm sàng → Copilot không trích.
CLINICIAN_EXCLUDED_TYPES = {"patient_education"}


class CopilotState(TypedDict, total=False):
    record: PatientRecord
    intake: IntakeProfile
    trace_id: str
    trace_events: list[dict]
    facts: list[BriefFact]
    red_flags: list[RedFlag]
    suggestions: list[ScreeningSuggestion]
    risk_factors: list[RiskFactor]
    gaps: list[str]
    questions: list[str]
    sources: list[Source]
    summary: str
    draft_plan: ScreeningPlan | None
    deadline: float  # R1: mốc time.monotonic() hết ngân sách gọi LLM


class _BriefDraft(BaseModel):
    summary: str
    key_facts: list[BriefFact] = Field(default_factory=list)
    questions_to_clarify: list[str] = Field(default_factory=list, max_length=5)


class _AnswerDraft(BaseModel):
    answer: str
    source_ids: list[str] = Field(default_factory=list)
    insufficient_evidence: bool = False


def record_sources(record: PatientRecord) -> list[Source]:
    return [
        Source(doc_id=f"record:{e.id}", title="Hồ sơ bệnh nhân", section=e.kind, excerpt=e.summary)
        for e in record.events
        if e.summary.strip()
    ]


class ClinicalCopilot:
    def __init__(self, use_llm: bool = True, dense: bool = True) -> None:
        self.use_llm = use_llm
        self.dense = dense
        self.model_name = settings.llm_model if use_llm else "mock"
        g = StateGraph(CopilotState)
        for name, fn, inputs in [
            ("load_record", self._load_record, ("record",)),
            ("eligibility", self._eligibility, ("intake", "record", "red_flags")),
            ("retrieve", self._retrieve, ("intake", "suggestions")),
            ("draft_brief", self._draft_brief, (
                "record", "intake", "suggestions", "gaps", "red_flags", "risk_factors",
            )),
            ("draft_plan", self._draft_plan, ("suggestions", "red_flags")),
        ]:
            g.add_node(name, traced(AGENT, name, fn, inputs=inputs))
        g.set_entry_point("load_record")
        g.add_edge("load_record", "eligibility")
        g.add_edge("eligibility", "retrieve")
        g.add_edge("retrieve", "draft_brief")
        g.add_edge("draft_brief", "draft_plan")
        g.add_edge("draft_plan", END)
        self._graph = g.compile()

    # ------------------------------------------------------------------ brief

    def build_brief(self, record: PatientRecord) -> ClinicalBrief:
        trace_id = new_trace_id("brief")
        with (
            known_identifiers([record.full_name]),  # che họ tên bệnh nhân nếu lọt vào mốc hồ sơ gửi LLM
            langfuse_tracing.run(
                "copilot_brief", trace_id, metadata={"use_llm": self.use_llm, "event_count": len(record.events)}
            ) as lf_run,
        ):
            state = self._graph.invoke(
                CopilotState(
                    record=record, trace_id=trace_id, trace_events=[], sources=[], deadline=turn_deadline()
                ),
                config={"recursion_limit": GRAPH_RECURSION_LIMIT},
            )
            lf_run.finish(state.get("trace_events", []), state.get("summary"))
        provenance = self._provenance(state)
        plan = state.get("draft_plan")
        if plan is not None:
            plan = plan.model_copy(update={"provenance": provenance.model_copy(update={"evidence": _plan_docs(plan)})})
        return ClinicalBrief(
            summary=state["summary"],
            key_facts=state.get("facts", []),
            red_flags=state.get("red_flags", []),
            risk_factors=state.get("risk_factors", []),
            guideline_suggestions=state.get("suggestions", []),
            questions_to_clarify=state.get("questions", []),
            data_gaps=state.get("gaps", []),
            draft_plan=plan,
            disclaimer=COPILOT_DISCLAIMER_VI,
            generated_at=datetime.now(UTC),
            model=self.model_name,
            trace_id=state["trace_id"],
            trace_events=state.get("trace_events", []),
            provenance=provenance,
        )

    def _provenance(self, state: CopilotState) -> Provenance:
        snap = versions()
        suggestions = state.get("suggestions", [])
        docs = [src.doc_id for s in suggestions for src in s.sources] + [s.doc_id for s in state.get("sources", [])]
        return Provenance(
            evidence=list(dict.fromkeys(docs)),
            rule_ids=[s.rule_id for s in suggestions],
            rules_version=str(snap["rules_version"]),
            prompt_version=str(snap["prompt_version"]),
            model=self.model_name,
            index_version=snap["index_version"] if isinstance(snap["index_version"], str) else None,
            corpus_version=str(snap["corpus_version"]),
            index_stale=snap["index_stale"] if isinstance(snap["index_stale"], bool) else None,
        )

    def _load_record(self, state: CopilotState) -> dict:
        record = state["record"]
        from_profile = intake_tool.from_profile(record.profile) if record.profile else None
        intake = intake_tool.merge(from_profile, record.intake)
        codes = list(intake.symptom_codes)
        # R2: triệu chứng nêu trong lý do khám hoặc tóm tắt hồ sơ (văn bản tự do) cũng là red-flag.
        codes += codes_from_text(record.reason_for_visit or "")
        for event in record.events:
            if event.kind == "red_flag.detected":
                codes += [str(c) for c in event.data.get("codes", [])]
            if event.kind not in _NO_RED_FLAG_SCAN:
                codes += codes_from_text(event.summary)
        red_flag = result_for_codes(codes)
        facts = [BriefFact(text=e.summary, event_ids=[e.id]) for e in record.events if e.kind in FACT_KINDS]
        return {
            "intake": intake,
            "red_flags": red_flag.flags,
            "facts": facts,
            "trace_attrs": {
                "event_count": len(record.events),
                "red_flag": red_flag.detected,
                "red_flag_codes": ",".join(f.code for f in red_flag.flags),
                **versions(),
            },
        }

    def _eligibility(self, state: CopilotState) -> dict:
        intake = state["intake"]
        result = evaluate(intake)
        record = state["record"]
        screened: set[str] = set()
        for e in record.events:
            if e.kind in {"reminder.done", "encounter.finalized"}:
                screened.update(str(c) for c in e.data.get("cancer_types", []))
        gaps: list[str] = []
        if intake.age is None:
            gaps.append("Thiếu tuổi.")
        if intake.gender is None:
            gaps.append("Thiếu giới tính.")
        questions: list[str] = []
        if state.get("red_flags"):
            gaps.append("Có dấu hiệu cảnh báo: ưu tiên đánh giá chẩn đoán; chưa soạn kế hoạch tầm soát định kỳ.")
            questions.append(
                "Thời điểm xuất hiện và diễn tiến của: "
                + ", ".join(f.symptom.lower() for f in state["red_flags"])
                + "?"
            )
        for s in result.suggestions:
            if s.cancer_type.value not in screened:
                gaps.append(f"Chưa ghi nhận lần tầm soát {LABEL_VI[s.cancer_type]} gần nhất (ngày, phương pháp).")
                questions.append(f"Lần tầm soát {LABEL_VI[s.cancer_type]} gần nhất là khi nào, bằng phương pháp gì?")
        if intake.smoking and intake.pack_years is None:
            gaps.append("Chưa có số gói-năm.")
            questions.append("Ước tính số gói-năm (số gói/ngày × số năm hút)?")
        if any(s.cancer_type == CancerType.lung for s in result.suggestions):
            questions.append("Hiện còn hút thuốc không? Nếu đã bỏ, cách đây bao nhiêu năm (tiêu chí ≤ 15 năm)?")
        for cancer_type in intake.family_history:
            if cancer_type != CancerType.other:
                questions.append(f"Người thân nào mắc {LABEL_VI[cancer_type]}, phát hiện ở tuổi nào?")
        if intake.hepatitis_b_or_c or intake.cirrhosis:
            questions.append("Tình trạng viêm gan/xơ gan hiện tại và lần đánh giá xơ hoá gan gần nhất?")
        return {
            "suggestions": result.suggestions,
            "risk_factors": result.risk_factors,
            "gaps": gaps,
            "questions": list(dict.fromkeys(questions))[:8],
            "trace_attrs": {
                "suggestion_count": len(result.suggestions),
                "gap_count": len(gaps),
                "rules": ",".join(s.rule_id for s in result.suggestions),
            },
        }

    def _retrieve(self, state: CopilotState) -> dict:
        types = {s.cancer_type for s in state.get("suggestions", [])} | set(state["intake"].family_history)
        if not types:
            return {"sources": [], "trace_attrs": {"source_count": 0, "mode": "skipped"}}
        query = "tầm soát " + " ".join(LABEL_VI[t] for t in types) + " đối tượng ngoại lệ lưu ý"
        result = retrieve(
            query, gender=state["intake"].gender, cancer_types=types, exclude_types=CLINICIAN_EXCLUDED_TYPES,
            dense=self.dense,
        )
        return {
            "sources": result.sources,
            "trace_details": {"query": query},
            "trace_attrs": {
                "source_count": len(result.sources),
                "mode": result.mode,
                "dense": result.dense_status,
                "top_docs": ",".join(s.doc_id for s in result.sources[:3]),
            },
        }

    def _template_summary(self, state: CopilotState) -> str:
        record, intake = state["record"], state["intake"]
        who = ", ".join(
            x
            for x in [record.full_name, _GENDER_VI.get(intake.gender), f"{intake.age} tuổi" if intake.age else None]
            if x
        )
        parts = [f"Bệnh nhân {who}." if who else "Bệnh nhân chưa có đủ thông tin nhân khẩu."]
        if record.reason_for_visit:
            parts.append(f"Lý do khám: {record.reason_for_visit}")
        if state.get("red_flags"):
            parts.append("Có dấu hiệu cảnh báo: " + ", ".join(f.symptom.lower() for f in state["red_flags"]) + ".")
        if state.get("risk_factors"):
            reasons = [r for f in state["risk_factors"] for r in f.reasons]
            parts.append("Yếu tố nguy cơ ghi nhận: " + "; ".join(reasons).lower() + ".")
        if state.get("suggestions"):
            parts.append(
                "Guideline gợi ý: "
                + "; ".join(f"{LABEL_VI[s.cancer_type]} ({s.method})" for s in state["suggestions"])
                + "."
            )
        return " ".join(parts)

    def _draft_brief(self, state: CopilotState) -> dict:
        summary = self._template_summary(state)
        if not self.use_llm:
            return {"summary": summary, "trace_attrs": {"generator": "template"}}
        record = state["record"]
        known = {e.id for e in record.events}
        # C1: chọn mốc theo tầng; mốc cảnh báo / kết luận gần nhất / tiền sử luôn có mặt, phần còn lại gộp một dòng.
        relevant = {s.cancer_type for s in state.get("suggestions", [])} | set(state["intake"].family_history)
        selection = select_events(record.events, cancer_types=relevant)
        # S1: chọn mốc trên hồ sơ GỐC (mốc cảnh báo không bị mất), rồi ẩn tóm tắt có dấu hiệu chỉ dẫn cho AI trước khi
        # vào prompt; mọi bước sau (bằng chứng số, khôi phục mốc tầng 0) dùng bản đã ẩn.
        record, quarantined = quarantine_record(record)
        if quarantined:
            safe = {e.id: e for e in record.events}
            selection = replace(selection, included=[safe[e.id] for e in selection.included])
        context_attrs = selection.trace_attrs() | {"events_quarantined": len(quarantined)}
        events = selection.render()
        suggestions_json = json.dumps(
            [s.model_dump(mode="json", exclude={"sources"}) for s in state.get("suggestions", [])], ensure_ascii=False
        )
        intake_json = json.dumps(state["intake"].model_dump(mode="json"), ensure_ascii=False)
        prompt = COPILOT_BRIEF_PROMPT.format(
            events=events or "(trống)",
            intake=intake_json,
            reason=record.reason_for_visit or "chưa ghi",
            suggestions=suggestions_json,
            gaps="\n".join(state.get("gaps", [])) or "không",
        )
        context_attrs["prompt_chars"] = len(prompt)
        from ai_core.llm import classify_llm_error, invoke_structured

        try:
            draft = _BriefDraft.model_validate(
                invoke_structured(
                    _BriefDraft,
                    [SystemMessage(content=COPILOT_SYSTEM_PROMPT), HumanMessage(content=prompt)],
                    state.get("deadline"),
                )
            )
        except Exception as exc:  # noqa: BLE001
            kind = classify_llm_error(exc)
            logger.warning(
                "copilot_llm_unavailable trace_id=%s error_type=%s llm_error_type=%s",
                state["trace_id"],
                type(exc).__name__,
                kind,
            )
            return {
                "summary": summary,
                "trace_attrs": {"generator": "template_fallback", "guard": "llm_error", "llm_error_type": kind}
                | error_attrs(exc)
                | context_attrs,
            }
        evidence = [e.summary for e in record.events] + [intake_json, suggestions_json, record.reason_for_visit or ""]

        def problem(text: str) -> str | None:
            return unsafe_output(text) or ("ungrounded_number" if ungrounded_numbers(text, evidence) else None)

        # Tóm tắt bị chặn chỉ thay phần tóm tắt: key_facts và câu hỏi được kiểm riêng từng mục ở dưới.
        guard_attrs: dict = {"generator": "llm", "guard": "pass"}
        llm_summary = draft.summary.strip()
        blocked_by = problem(llm_summary) if llm_summary else "empty"
        if blocked_by is None:
            summary = llm_summary
        else:
            guard_attrs["blocked_by"] = blocked_by  # quy tắc nào đã chặn — đọc được ngay trên Langfuse
            if bad := ungrounded_numbers(llm_summary, evidence):
                guard_attrs["ungrounded"] = ", ".join(bad[:5])
            if trimmed := trim_output(llm_summary, problem, SOFT_BRIEF) if llm_summary else None:
                summary, count = trimmed
                guard_attrs |= {"guard": "pass_trimmed", "trimmed": count}
            else:
                guard_attrs |= {"generator": "template_fallback", "guard": "summary_blocked"}
        by_id = {e.id: e for e in record.events}
        llm_facts: list[BriefFact] = []
        for fact in draft.key_facts:
            cited = [i for i in dict.fromkeys(fact.event_ids) if i in known]
            # Mỗi con số trong fact phải có trong chính các mốc được trích (chống gán số bịa cho event có thật).
            fact_evidence = [f"{by_id[i].summary} {json.dumps(by_id[i].data, ensure_ascii=False)}" for i in cited]
            if cited and not unsafe_output(fact.text) and not ungrounded_numbers(fact.text, fact_evidence):
                llm_facts.append(BriefFact(text=fact.text, event_ids=cited))
        llm_questions = [
            q
            for q in draft.questions_to_clarify
            if q.strip() and not unsafe_output(q) and not ungrounded_numbers(q, evidence)
        ]
        dropped = len(draft.key_facts) - len(llm_facts)
        facts = llm_facts or state.get("facts", [])
        # C1: mốc tầng 0 (cảnh báo, kết luận gần nhất, tiền sử) mà LLM không trích → thêm nguyên văn vào key_facts.
        cited_ids = {i for f in facts for i in f.event_ids}
        restored = [
            BriefFact(text=e.summary, event_ids=[e.id])
            for e in record.events
            if e.id in selection.safety_ids and e.id not in cited_ids
        ]
        questions = list(dict.fromkeys([*llm_questions, *state.get("questions", [])]))[:8]
        return {
            "summary": summary,
            "facts": [*facts, *restored],
            "questions": questions,
            "trace_attrs": {
                **guard_attrs,
                "facts_dropped": dropped,
                "facts_restored": len(restored),
                "questions_dropped": len(draft.questions_to_clarify) - len(llm_questions),
            }
            | context_attrs,
        }

    def _draft_plan(self, state: CopilotState) -> dict:
        if state.get("red_flags"):
            return {"draft_plan": None, "trace_attrs": {"has_plan": False, "reason": "red_flag"}}
        items = [
            PlanItem(
                cancer_type=s.cancer_type,
                method=s.method,
                start_age=s.start_age,
                interval_months=s.interval_months,
                next_due=None,
                rationale=" ".join(x for x in [f"{s.applies_because}.", s.note] if x),
                sources=s.sources,
                priority=1 if s.elevated_risk else 2,
            )
            for s in state.get("suggestions", [])
            if s.interval_months
        ]
        if not items:
            return {"draft_plan": None, "trace_attrs": {"has_plan": False}}
        plan = validate_plan(
            ScreeningPlan(
                items=items,
                general_advice="Bác sĩ xác nhận ngày hẹn dựa trên lịch sử tầm soát trước khi phê duyệt.",
                generated_at=datetime.now(UTC),
                model=self.model_name,
            )
        )
        return {"draft_plan": plan, "trace_attrs": {"has_plan": True, "item_count": len(items)}}

    # ------------------------------------------------------------------ hỏi đáp

    @with_llm_usage
    def ask(self, question: str, record: PatientRecord, history: list[ChatTurn]) -> QuestionAnswer:
        with known_identifiers([record.full_name]):
            return self._traced_ask(question, record, history)

    def _traced_ask(self, question: str, record: PatientRecord, history: list[ChatTurn]) -> QuestionAnswer:
        trace_id = new_trace_id("copilot")
        with langfuse_tracing.run("copilot_qa", trace_id, input_text=question) as lf_run, measure_llm() as llm_ms:
            answer = self._ask(question, record, history, trace_id)
            if llm_ms and answer.trace_events:
                answer.trace_events[-1]["llm_ms"] = round(sum(llm_ms))
            lf_run.finish(answer.trace_events, answer.answer)
        return answer

    def _ask(self, question: str, record: PatientRecord, history: list[ChatTurn], trace_id: str) -> QuestionAnswer:
        if is_out_of_scope_request(question):
            return QuestionAnswer(
                answer=(
                    "Copilot không đưa ra chẩn đoán, không diễn giải kết quả cận lâm sàng và không tư vấn điều trị. "
                    "Có thể hỏi về guideline tầm soát hoặc dữ kiện trong hồ sơ."
                ),
                disclaimer=COPILOT_DISCLAIMER_VI,
                trace_id=trace_id,
                insufficient_evidence=True,
                trace_events=[{"node": "input_guard", "status": "ok", "out_of_scope": True}],
            )
        # Lọc theo giới của bệnh nhân (như _retrieve); không lọc tuổi vì bác sĩ hay hỏi mốc tuổi sắp tới.
        from_profile = intake_tool.from_profile(record.profile) if record.profile else None
        gender = gender_filter(intake_tool.merge(from_profile, record.intake).gender)
        # Q7: câu hỏi ngoài miền/ngoài kho → không trích guideline (dữ kiện hồ sơ vẫn trả lời được).
        gate = relevance_gate(question)
        guideline = (
            []
            if gate
            else retrieve(question, gender=gender, exclude_types=CLINICIAN_EXCLUDED_TYPES, dense=self.dense).sources
        )
        # S1: mốc hồ sơ có dấu hiệu chỉ dẫn cho AI không được vào prompt hay câu trả lời trích xuất.
        ai_record, quarantined = quarantine_record(record)
        candidates = guideline + record_sources(ai_record)
        scores = BM25([tokenize(f"{s.title} {s.section} {s.excerpt}") for s in candidates]).scores(tokenize(question))
        ranked = [s for s, sc in sorted(zip(candidates, scores, strict=True), key=lambda x: -x[1]) if sc > 0][:6]
        events: list[dict] = [
            {
                "node": "retrieve",
                "status": "ok",
                "source_count": len(ranked),
                "top_docs": ",".join(s.doc_id for s in ranked[:3]),
                "record_quarantined": len(quarantined),
            }
            | ({"relevance_gate": gate.split(":")[0]} if gate else {})
        ]
        fallback = self._extractive_answer(ranked, trace_id, events)
        if not self.use_llm or not ranked:
            return fallback
        from ai_core.llm import classify_llm_error, invoke_structured

        # C1: mốc tầng 0 (cảnh báo, kết luận gần nhất, tiền sử) luôn có trong ngữ cảnh, dù BM25 không xếp hạng cao.
        safety_ids = select_events(record.events, max_optional=0).safety_ids
        ranked_ids = {s.doc_id for s in ranked}
        safety_sources = [
            s
            for s in record_sources(ai_record)
            if s.doc_id.removeprefix("record:") in safety_ids and s.doc_id not in ranked_ids
        ]
        record_context = [s for s in ranked if s.doc_id.startswith("record:")] + safety_sources
        events[0]["record_safety_added"] = len(safety_sources)
        allowed = {s.doc_id: s for s in [*ranked, *safety_sources]}
        prompt = COPILOT_QA_PROMPT.format(
            question=question,
            record=json.dumps([s.model_dump() for s in record_context], ensure_ascii=False),
            sources=json.dumps(
                [s.model_dump() for s in ranked if not s.doc_id.startswith("record:")], ensure_ascii=False
            ),
            history=json.dumps([t.model_dump() for t in clip_history(history)], ensure_ascii=False),
        )
        try:
            draft = _AnswerDraft.model_validate(
                invoke_structured(
                    _AnswerDraft,
                    [SystemMessage(content=COPILOT_SYSTEM_PROMPT), HumanMessage(content=prompt)],
                    turn_deadline(),
                )
            )
        except Exception as exc:  # noqa: BLE001
            kind = classify_llm_error(exc)
            logger.warning(
                "copilot_qa_unavailable trace_id=%s error_type=%s llm_error_type=%s", trace_id, type(exc).__name__, kind
            )
            return fallback.model_copy(
                update={
                    "trace_events": [
                        *fallback.trace_events,
                        {
                            "node": "generate",
                            "status": "fallback",
                            "guard": "llm_error",
                            "llm_error_type": kind,
                            **error_attrs(exc),
                        },
                    ]
                }
            )
        citations = [allowed[d] for d in dict.fromkeys(draft.source_ids) if d in allowed]
        evidence = [s.excerpt for s in [*ranked, *safety_sources]] + [question]
        if draft.insufficient_evidence:
            # LLM tự nhận thiếu căn cứ → trả căn cứ trích xuất (xác định), không dùng văn bản LLM.
            return fallback.model_copy(
                update={
                    "answer": "Chưa đủ căn cứ để trả lời chắc chắn câu hỏi này. " + fallback.answer,
                    "insufficient_evidence": True,
                    "trace_events": [
                        *fallback.trace_events,
                        {"node": "output_guard", "status": "insufficient", "guard": "insufficient_evidence"},
                    ],
                }
            )
        answer = draft.answer.strip()

        def problem(text: str) -> str | None:
            return unsafe_output(text) or ("ungrounded_number" if ungrounded_numbers(text, evidence) else None)

        bad_numbers = ungrounded_numbers(answer, evidence)
        reason = (
            ("empty" if not answer else None)
            or unsafe_output(answer)
            or (None if citations else "uncited")
            or ("ungrounded_number" if bad_numbers else None)
        )
        guard_attrs: dict = {"guard": "pass"}
        if reason in SOFT_NUMBER and (trimmed := trim_output(answer, problem, SOFT_NUMBER)):
            answer, count = trimmed
            guard_attrs = {"guard": "pass_trimmed", "blocked_by": reason, "trimmed": count,
                           "ungrounded": ", ".join(bad_numbers[:5])}
            reason = None
        if reason:
            event: dict = {"node": "output_guard", "status": "blocked", "guard": reason}
            if bad_numbers:
                event["ungrounded"] = ", ".join(bad_numbers[:5])
            fallback.trace_events.append(event)
            return fallback
        return QuestionAnswer(
            answer=answer,
            sources=citations,
            disclaimer=COPILOT_DISCLAIMER_VI,
            trace_id=trace_id,
            insufficient_evidence=False,
            trace_events=[*events, {"node": "respond", "status": "ok", "generator": "llm", "cited": len(citations),
                                      **guard_attrs}],
        )

    @staticmethod
    def _extractive_answer(ranked: list[Source], trace_id: str, events: list[dict]) -> QuestionAnswer:
        if not ranked:
            return QuestionAnswer(
                answer="Chưa tìm thấy căn cứ trong hồ sơ hoặc guideline hiện có cho câu hỏi này.",
                disclaimer=COPILOT_DISCLAIMER_VI,
                trace_id=trace_id,
                insufficient_evidence=True,
                trace_events=events,
            )
        def _first_content_line(excerpt: str) -> str:
            content = [ln.strip() for ln in excerpt.splitlines() if ln.strip() and not ln.lstrip().startswith("#")]
            return (content[0] if content else excerpt.strip())[:280]

        lines = [f"• [{s.title} — {s.section}] {_first_content_line(s.excerpt)}" for s in ranked[:3]]
        return QuestionAnswer(
            answer="Các căn cứ liên quan nhất:\n" + "\n".join(lines),
            sources=ranked[:3],
            disclaimer=COPILOT_DISCLAIMER_VI,
            trace_id=trace_id,
            trace_events=[*events, {"node": "respond", "status": "ok", "generator": "extractive"}],
        )


def _plan_docs(plan: ScreeningPlan) -> list[str]:
    return list(dict.fromkeys(src.doc_id for item in plan.items for src in item.sources))
