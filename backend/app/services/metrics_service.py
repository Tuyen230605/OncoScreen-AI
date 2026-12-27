"""Chỉ số vận hành & quan sát AI cho dashboard bác sĩ."""

from __future__ import annotations

from ai_core.diagnostics import diagnose, summarize
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import AgentRun, Appointment, AuditLog, Consultation, Encounter
from app.schemas.common import Page
from app.schemas.metrics import AgentIssueOut, AgentRunOut, MetricsOut
from app.services import llm_health


def _percentile(values: list[float], q: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    index = min(len(ordered) - 1, max(0, round(q * (len(ordered) - 1))))
    return round(ordered[index], 1)


def _count(db: Session, model, *where) -> int:
    return db.scalar(select(func.count()).select_from(model).where(*where)) or 0


def _ratio(part: float, whole: float, digits: int = 3) -> float:
    return round(part / whole, digits) if whole else 0.0


def _economics(db: Session) -> dict:
    """Chi phí/token theo lượt (request), lượt thành công, và hành trình (patient_id, chưa gắn → consultation_id).

    Lượt thành công = không bị guard chặn và không rơi về fallback vì lỗi LLM. Lượt chưa biết giá không cộng vào
    chi phí (cost_known_ratio báo phần đã biết) — không đoán giá.
    """
    rows = db.execute(
        select(
            AgentRun.llm_calls,
            AgentRun.input_tokens,
            AgentRun.output_tokens,
            AgentRun.usage_estimated,
            AgentRun.cost_usd,
            AgentRun.guard_blocked,
            AgentRun.fallback_reason,
            AgentRun.patient_id,
            AgentRun.consultation_id,
        )
    ).all()
    total = len(rows)
    llm = [r for r in rows if r.llm_calls]
    cost = sum(r.cost_usd or 0.0 for r in rows)
    tokens = [float((r.input_tokens or 0) + (r.output_tokens or 0)) for r in llm]
    successful = sum(1 for r in rows if not r.guard_blocked and not r.fallback_reason)
    journeys = {r.patient_id or r.consultation_id for r in rows if r.patient_id or r.consultation_id}
    errors: dict[str, int] = {}
    for r in rows:
        if r.fallback_reason:
            errors[r.fallback_reason] = errors.get(r.fallback_reason, 0) + 1
    return {
        "llm_runs": len(llm),
        "llm_calls_per_request": _ratio(sum(r.llm_calls for r in llm), total, 2),
        "tokens_per_request_p50": _percentile(tokens, 0.5),
        "tokens_per_request_p95": _percentile(tokens, 0.95),
        "usage_estimated_ratio": _ratio(sum(1 for r in llm if r.usage_estimated), len(llm)),
        "cost_usd_total": round(cost, 6),
        "cost_known_ratio": _ratio(sum(1 for r in llm if r.cost_usd is not None), len(llm)) if llm else 1.0,
        "cost_per_request": round(cost / total, 6) if total else 0.0,
        "cost_per_successful_task": round(cost / successful, 6) if successful else 0.0,
        "cost_per_patient_journey": round(cost / len(journeys), 6) if journeys else 0.0,
        "llm_error_rate": _ratio(sum(errors.values()), total),
        "llm_errors_by_reason": errors,
    }


FAST_REVIEW_SECONDS = 30  # H1/Q8: "duyệt < 30 s và không sửa" — chỉ đo, không chặn bác sĩ


def _review(db: Session) -> dict:
    """H1 — automation bias và toàn vẹn phê duyệt trên các lần khám đã kết thúc (chỉ đo)."""
    from app.services.encounter_service import integrity

    rows = db.scalars(select(Encounter).where(Encounter.status == "finalized")).all()
    measured = [e for e in rows if e.plan_edited is not None]
    unedited = [e for e in measured if not e.plan_edited]
    fast = [e for e in unedited if e.review_seconds is not None and e.review_seconds < FAST_REVIEW_SECONDS]
    by_doctor: dict[str, dict] = {}
    for e in measured:
        d = by_doctor.setdefault(e.doctor_id, {"finalized": 0, "unedited": 0, "fast_unedited": 0, "seconds": []})
        d["finalized"] += 1
        d["unedited"] += int(not e.plan_edited)
        d["fast_unedited"] += int(e in fast)
        if e.review_seconds is not None:
            d["seconds"].append(e.review_seconds)
    mismatches = sum(1 for e in rows if integrity(e) == "mismatch")
    return {
        "review_seconds_p50": _percentile([e.review_seconds for e in measured if e.review_seconds is not None], 0.5),
        "approved_unedited_rate": _ratio(len(unedited), len(measured)),
        "fast_unedited_rate": _ratio(len(fast), len(measured)),
        "review_by_doctor": [
            {
                "doctor_id": doctor_id,
                "finalized": d["finalized"],
                "unedited_rate": _ratio(d["unedited"], d["finalized"]),
                "fast_unedited_rate": _ratio(d["fast_unedited"], d["finalized"]),
                "review_seconds_p50": _percentile(d["seconds"], 0.5),
            }
            for doctor_id, d in sorted(by_doctor.items())
        ],
        "approval_integrity_mismatches": mismatches,
    }


def metrics(db: Session) -> MetricsOut:
    appointments = dict(db.execute(select(Appointment.status, func.count()).group_by(Appointment.status)).all())
    runs = db.execute(
        select(AgentRun.latency_ms, AgentRun.guard_blocked, AgentRun.insufficient_evidence, AgentRun.events)
    ).all()
    diagnosis = summarize([diagnose(r[3] or []) for r in runs])
    latencies = [r[0] for r in runs]
    total_runs = len(runs)
    return MetricsOut(
        consultations=_count(db, Consultation),
        linked_consultations=_count(db, Consultation, Consultation.patient_id.is_not(None)),
        red_flag_consultations=_count(db, Consultation, Consultation.red_flag.is_(True)),
        booking_suggested=_count(db, Consultation, Consultation.next_action.in_(["suggest_booking", "urgent_care"])),
        appointments_by_status=appointments,
        encounters_finalized=_count(db, Encounter, Encounter.status == "finalized"),
        plans_edited_by_doctor=_count(db, AuditLog, AuditLog.action == "plan.edit"),
        agent_runs=total_runs,
        agent_fallback_rate=round(sum(1 for r in runs if r[1]) / total_runs, 3) if total_runs else 0.0,
        agent_insufficient_rate=round(sum(1 for r in runs if r[2]) / total_runs, 3) if total_runs else 0.0,
        agent_latency_ms_p50=_percentile(latencies, 0.5),
        agent_latency_ms_p95=_percentile(latencies, 0.95),
        agent_outcomes=diagnosis["outcomes"],
        agent_issues=[AgentIssueOut(**i) for i in diagnosis["issues"]],
        **_economics(db),
        **(review := _review(db)),
        red_flag_semantic=llm_health.red_flag_semantic_status(),
        alerts=llm_health.compute_alerts(db) + _integrity_alerts(review["approval_integrity_mismatches"]),
    )


def _integrity_alerts(mismatches: int) -> list[dict]:
    if not mismatches:
        return []
    return [
        {
            "code": "approval_integrity_mismatch",
            "severity": "critical",
            "message": f"{mismatches} lần khám có nội dung đã duyệt bị thay đổi ngoài luồng (lệch approval_hash).",
        }
    ]


def agent_runs(db: Session, agent: str | None, page: int, page_size: int) -> Page[AgentRunOut]:
    q = select(AgentRun)
    if agent:
        q = q.where(AgentRun.agent == agent)
    total = db.scalar(select(func.count()).select_from(q.subquery())) or 0
    rows = db.scalars(q.order_by(AgentRun.created_at.desc()).offset((page - 1) * page_size).limit(page_size)).all()
    return Page(items=[AgentRunOut.model_validate(r) for r in rows], total=total, page=page, page_size=page_size)
