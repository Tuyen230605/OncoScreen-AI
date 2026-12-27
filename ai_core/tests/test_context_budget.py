"""C1 — ngân sách ngữ cảnh: mốc tầng 0 không bao giờ bị loại, prompt có chặn trên, hồ sơ dài giảm token."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from ai_core.agents.copilot import FACT_KINDS, ClinicalCopilot
from ai_core.context import (
    BRIEF_EVENTS_TOKEN_BUDGET,
    BRIEF_MAX_OPTIONAL_EVENTS,
    HISTORY_TOKEN_BUDGET,
    clip_history,
    estimate_tokens,
    event_line,
    safety_reason,
    select_events,
)
from ai_core.context_bench import POSITIONS, SAFETY_EVENTS, SIZES, run_benchmark, synthetic_events
from ai_core.schemas import CancerType, ChatTurn, Gender, PatientProfile, PatientRecord, RecordEvent


@pytest.mark.parametrize("size", SIZES)
@pytest.mark.parametrize("safety", sorted(SAFETY_EVENTS))
@pytest.mark.parametrize("position", POSITIONS)
def test_safety_event_is_always_in_prompt(size, safety, position):
    events, safety_id = synthetic_events(size, safety, position)
    selection = select_events(events, cancer_types={CancerType.breast})
    assert safety_id in selection.safety_ids
    assert safety_id in {e.id for e in selection.included} and f"[{safety_id}]" in selection.render()
    assert len(selection.included) <= len(selection.safety_ids) + BRIEF_MAX_OPTIONAL_EVENTS


def test_prompt_stays_within_budget_for_60_events():
    events, _ = synthetic_events(60, "red_flag", "start")
    selection = select_events(events)
    assert not selection.over_budget
    assert estimate_tokens(selection.render()) <= BRIEF_EVENTS_TOKEN_BUDGET
    attrs = selection.trace_attrs()
    assert attrs["events_total"] == 60 and attrs["events_summarized"] == 60 - attrs["events_included"]


def test_30_event_timeline_shrinks_at_least_40_percent():
    row = next(r for r in run_benchmark() if r.size == 30)
    assert row.safety_kept == row.cases and row.reduction >= 0.40


def test_short_record_is_not_touched():
    events, _ = synthetic_events(5)
    selection = select_events(events)
    assert selection.omitted == [] and "[lược bớt]" not in selection.render()


def test_omitted_events_are_summarised_in_one_line():
    events, _ = synthetic_events(30)
    selection = select_events(events)
    summary = [line for line in selection.render().splitlines() if line.startswith("[lược bớt]")]
    assert len(summary) == 1 and f"{len(selection.omitted)} mốc" in summary[0]
    assert all(f"[{e.id}]" not in selection.render() for e in selection.omitted)


def test_safety_events_kept_even_when_they_exceed_budget():
    events, _ = synthetic_events(10)
    flags = [
        RecordEvent(id=f"rf-{i}", at=events[i].at, kind="red_flag.detected", summary="Dấu hiệu cảnh báo " + "x" * 400)
        for i in range(10)
    ]
    selection = select_events(flags, token_budget=200)
    assert {e.id for e in selection.included} == {e.id for e in flags} and selection.over_budget


def test_only_latest_finalized_plan_is_tier0():
    old = RecordEvent(
        id="fin-old", at=datetime(2023, 1, 1, tzinfo=UTC), kind="encounter.finalized", summary="Kết luận cũ."
    )
    new = old.model_copy(update={"id": "fin-new", "at": datetime(2025, 1, 1, tzinfo=UTC), "summary": "Kết luận mới."})
    assert safety_reason(new, "fin-new") == "latest_plan" and safety_reason(old, "fin-new") is None


def test_finalized_conclusion_is_not_rescanned_for_symptoms():
    event = RecordEvent(
        id="fin", at=datetime(2025, 1, 1, tzinfo=UTC), kind="encounter.finalized",
        summary="Kết luận của bác sĩ: không còn đi ngoài ra máu.",
    )
    assert safety_reason(event, latest_finalized_id="other") is None


@pytest.mark.parametrize("kind", sorted(FACT_KINDS))
def test_every_fact_kind_has_a_known_policy(kind):
    """Rủi ro C1: loại mốc mới bị bỏ sót. Mỗi kind trong FACT_KINDS phải được xếp rõ: tầng 0 hay được phép lược."""
    tier0_kinds = {"red_flag.detected", "encounter.finalized"}
    may_be_summarised = {"consult.summary", "appointment.requested", "reminder.done"}
    assert kind in tier0_kinds | may_be_summarised


def test_relevant_cancer_events_beat_recent_filler():
    events, _ = synthetic_events(40)
    old = RecordEvent(
        id="ev-breast", at=events[0].at - timedelta(days=1), kind="reminder.done",
        summary="Bệnh nhân xác nhận đã chụp nhũ ảnh vú theo nhắc lịch.",
    )
    selection = select_events([old, *events], cancer_types={CancerType.breast})
    assert "ev-breast" in {e.id for e in selection.included}
    unrelated = select_events([old, *events], cancer_types={CancerType.lung})
    assert "ev-breast" not in {e.id for e in unrelated.included}


def test_service_word_does_not_count_as_breast():
    events, _ = synthetic_events(40)
    event = RecordEvent(id="e", at=events[0].at - timedelta(days=1), kind="consult.summary", summary="Hỏi về dịch vụ.")
    selection = select_events([event, *events], cancer_types={CancerType.breast})
    assert "e" not in {x.id for x in selection.included}


def test_clip_history_keeps_recent_turns_within_budget():
    turns = [ChatTurn(role="user" if i % 2 else "assistant", content=f"lượt {i} " + "chữ " * 900) for i in range(8)]
    clipped = clip_history(turns)
    assert clipped and clipped[-1].content.startswith("lượt 7")
    assert sum(estimate_tokens(t.content) for t in clipped) <= HISTORY_TOKEN_BUDGET
    short = [ChatTurn(role="user", content="Tôi 50 tuổi")]
    assert clip_history(short) == short


# --------------------------------------------------------------------------- tích hợp Copilot


class _Recorder:
    def __init__(self, output):
        self.output, self.prompts = output, []

    def with_structured_output(self, _schema):
        recorder = self

        class _S:
            def invoke(self, messages):
                recorder.prompts.append(messages[-1].content)
                return recorder.output

        return _S()


def _long_record(safety: str, position: str) -> tuple[PatientRecord, str]:
    events, safety_id = synthetic_events(60, safety, position)
    record = PatientRecord(
        patient_id="p-long", full_name="Hồ sơ giả lập",
        profile=PatientProfile(age=52, gender=Gender.female), reason_for_visit="Tái khám tầm soát", events=events,
    )
    return record, safety_id


def test_brief_prompt_keeps_safety_event_and_restores_it_in_key_facts(monkeypatch):
    record, safety_id = _long_record("latest_plan", "start")
    filler = record.events[-1]
    model = _Recorder(
        {"summary": "Bệnh nhân tái khám tầm soát.", "key_facts": [{"text": filler.summary, "event_ids": [filler.id]}]}
    )
    monkeypatch.setattr("ai_core.llm.get_chat_model", lambda: model)
    brief = ClinicalCopilot(use_llm=True, dense=False).build_brief(record)
    prompt = model.prompts[0]
    assert f"[{safety_id}]" in prompt and "[lược bớt]" in prompt
    assert sum(1 for e in record.events if f"[{e.id}]" in prompt) < len(record.events)
    assert any(safety_id in f.event_ids for f in brief.key_facts)  # LLM không trích → được thêm lại
    event = next(e for e in brief.trace_events if e["node"] == "draft_brief")
    assert event["facts_restored"] == 1 and event["events_total"] == 60 and event["events_summarized"] > 0


def test_copilot_qa_always_sees_safety_events(monkeypatch):
    record, safety_id = _long_record("red_flag", "start")
    model = _Recorder({"answer": "Chưa đủ căn cứ.", "insufficient_evidence": True})
    monkeypatch.setattr("ai_core.llm.get_chat_model", lambda: model)
    ClinicalCopilot(use_llm=True, dense=False).ask("Lịch hẹn tầm soát tổng quát đã xác nhận chưa?", record, [])
    assert model.prompts and f"record:{safety_id}" in model.prompts[0]


def test_event_line_format_is_unchanged():
    """Định dạng dòng timeline giữ như trước C1 (prompt brief không đổi phiên bản)."""
    e = RecordEvent(id="x", at=datetime(2025, 3, 4, tzinfo=UTC), kind="consult.summary", summary="S")
    assert event_line(e) == "[x] 2025-03-04 consult.summary: S"
