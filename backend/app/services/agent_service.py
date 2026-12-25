"""Cầu nối duy nhất tới ai_core. Mọi lời gọi AI đi qua đây (threadpool + map lỗi → 502 + ghi agent_runs)."""

from __future__ import annotations

import logging
from functools import partial
from time import monotonic

from ai_core.api import AgentError, get_agent, list_services
from ai_core.llm import available_models, use_model_override
from ai_core.schemas import (
    Answer,
    CancerType,
    ChatTurn,
    ClinicalBrief,
    EducationContent,
    IntakeProfile,
    NavigatorReply,
    PatientRecord,
    QuestionAnswer,
    Questionnaire,
    ScreeningPlan,
)
from fastapi import HTTPException, status
from fastapi.concurrency import run_in_threadpool
from sqlalchemy.orm import Session

from app.config import settings
from app.models import AgentRun

__all__ = ["agent_name", "list_services"]

log = logging.getLogger(__name__)


def _agent():
    return get_agent(force_mock=settings.use_mock_agent)


def agent_name() -> str:
    return _agent().name


async def _call(fn, *args, **kwargs):
    try:
        return await run_in_threadpool(partial(fn, *args, **kwargs))
    except AgentError as exc:
        # Chi tiết lỗi (có thể chứa dữ liệu đầu vào) chỉ ghi log, không trả về client.
        log.exception("AI Core lỗi khi gọi %s", getattr(fn, "__name__", fn))
        raise HTTPException(
            status.HTTP_502_BAD_GATEWAY, "Trợ lý AI tạm thời không xử lý được yêu cầu. Vui lòng thử lại sau."
        ) from exc


def _generator(events: list[dict]) -> str | None:
    for event in reversed(events):
        if "generator" in event:
            return str(event["generator"])
    return None


def summarize_usage(events: list[dict]) -> dict:
    """Gộp token/chi phí/model của các node có gọi LLM; chỉ đọc số, không đọc nội dung."""
    llm = [e for e in events if isinstance(e.get("llm_calls"), int) and e["llm_calls"] > 0]
    fallback = next((str(e["llm_error_type"]) for e in reversed(events) if e.get("llm_error_type")), None)
    if not llm:
        return {"fallback_reason": fallback}
    costs = [e.get("cost_usd") for e in llm]
    return {
        "model": next((str(e["model"]) for e in reversed(llm) if e.get("model")), None),
        "prompt_version": next((str(e["prompt_version"]) for e in reversed(llm) if e.get("prompt_version")), None),
        "llm_calls": sum(e["llm_calls"] for e in llm),
        "input_tokens": sum(int(e.get("input_tokens") or 0) for e in llm),
        "output_tokens": sum(int(e.get("output_tokens") or 0) for e in llm),
        "usage_estimated": any(bool(e.get("usage_estimated")) for e in llm),
        # Một node chưa biết giá → cả lượt chưa biết giá (không cộng thiếu).
        "cost_usd": round(sum(float(c) for c in costs), 6) if all(isinstance(c, int | float) for c in costs) else None,
        "fallback_reason": fallback,
    }


def record_run(
    db: Session,
    agent: str,
    *,
    trace_id: str,
    events: list[dict],
    started: float,
    patient_id: str | None = None,
    consultation_id: str | None = None,
    encounter_id: str | None = None,
    red_flag: bool = False,
    next_action: str | None = None,
    insufficient_evidence: bool = False,
) -> None:
    generator = _generator(events)
    db.add(
        AgentRun(
            agent=agent,
            trace_id=trace_id,
            patient_id=patient_id,
            consultation_id=consultation_id,
            encounter_id=encounter_id,
            latency_ms=round((monotonic() - started) * 1000, 1),
            generator=generator,
            red_flag=red_flag,
            next_action=next_action,
            insufficient_evidence=insufficient_evidence,
            guard_blocked=bool(generator and "fallback" in generator)
            or any(e.get("status") == "blocked" for e in events),
            events=events,
            **summarize_usage(events),
        )
    )


def list_available_models() -> tuple[str, list[dict[str, str]]]:
    return available_models(force_mock=settings.use_mock_agent)


def resolve_model_choice(model_id: str | None) -> dict[str, str]:
    default_id, models = list_available_models()
    by_id = {m["id"]: m for m in models}
    if not model_id:
        return by_id[default_id]
    if model_id not in by_id:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, f"Model '{model_id}' không khả dụng trên hệ thống")
    return by_id[model_id]


def navigator_questionnaire() -> Questionnaire:
    return _agent().navigator_questionnaire()


def _navigate_with_model(
    message: str | None,
    answers: list[Answer],
    intake: IntakeProfile,
    history: list[ChatTurn],
    choice: dict[str, str],
) -> NavigatorReply:
    if choice["provider"] == "mock":
        return get_agent(force_mock=True).navigate(message=message, answers=answers, intake=intake, history=history)
    with use_model_override(choice["provider"], choice["model"]):
        return get_agent(force_mock=False).navigate(message=message, answers=answers, intake=intake, history=history)


async def navigate(
    message: str | None,
    answers: list[Answer],
    intake: IntakeProfile,
    history: list[ChatTurn],
    *,
    model_id: str | None = None,
) -> tuple[NavigatorReply, dict[str, str]]:
    choice = resolve_model_choice(model_id)
    if model_id is None:
        reply = await _call(_agent().navigate, message=message, answers=answers, intake=intake, history=history)
        return reply, choice
    reply = await _call(_navigate_with_model, message, answers, intake, history, choice)
    return reply, choice


async def build_brief(record: PatientRecord) -> ClinicalBrief:
    return await _call(_agent().build_brief, record)


async def ask_copilot(question: str, record: PatientRecord, history: list[ChatTurn]) -> QuestionAnswer:
    return await _call(_agent().ask_copilot, question, record, history)


async def answer_question(question: str, approved_plan: ScreeningPlan | None) -> QuestionAnswer:
    return await _call(_agent().answer_question, question, approved_plan)


async def get_education(cancer_type: CancerType) -> EducationContent:
    return await _call(_agent().get_education, cancer_type)
