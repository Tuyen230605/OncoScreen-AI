"""O1 — token và chi phí theo node: lấy từ usage_metadata, ước lượng khi provider không trả, 0 với MockAgent."""

from __future__ import annotations

from typing import Any

import pytest
from langchain_core.messages import AIMessage
from pydantic import ValidationError

from ai_core import pricing
from ai_core.agents.copilot import ClinicalCopilot
from ai_core.agents.navigator import NavigatorAgent
from ai_core.config import settings
from ai_core.injection_eval import synthetic_record
from ai_core.mock import MockAgent
from ai_core.schemas import IntakeProfile
from ai_core.usage import LLMUsage, usage_scope

MESSAGE = "Tôi nữ 50 tuổi, chụp nhũ ảnh bao lâu một lần?"
REPLY = {"reply": "Theo hướng dẫn, phụ nữ 50 tuổi nên trao đổi với bác sĩ về chụp nhũ ảnh định kỳ.", "source_ids": []}


class RawModel:
    """Model giả hỗ trợ `include_raw=True` như langchain: trả {raw, parsed, parsing_error} kèm usage_metadata."""

    def __init__(self, usage: dict | None = None, parsing_error: Exception | None = None) -> None:
        self.usage, self.parsing_error = usage, parsing_error

    def with_structured_output(self, schema: type, include_raw: bool = False) -> Any:
        model = self

        class _Bound:
            def invoke(self, _messages: Any) -> Any:
                parsed: dict = {} if schema.__name__ == "_ExtractedIntake" else dict(REPLY)
                if schema.__name__ == "_AnswerDraft":
                    parsed = {"answer": "Có lịch hẹn tầm soát.", "source_ids": [], "insufficient_evidence": True}
                raw = AIMessage(content="{}", usage_metadata=model.usage) if model.usage else AIMessage(content="{}")
                return {"raw": raw, "parsed": None if model.parsing_error else parsed,
                        "parsing_error": model.parsing_error}

        return _Bound()


def _use(monkeypatch, model: Any, name: str = "google/gemma-3-4b-it:free", provider: str = "openrouter") -> None:
    monkeypatch.setattr("ai_core.llm.get_chat_model", lambda: model)
    monkeypatch.setattr(settings, "llm_model", name)
    monkeypatch.setattr(settings, "llm_provider", provider)


def _run() -> list[dict]:
    agent = NavigatorAgent(use_llm=True, dense=False)
    reply = agent.run(message=MESSAGE, answers=[], intake=IntakeProfile(), history=[])
    return reply.trace_events


def _llm_events(events: list[dict]) -> list[dict]:
    return [e for e in events if e.get("llm_calls")]


USAGE = {"input_tokens": 1200, "output_tokens": 80, "total_tokens": 1280}


def test_usage_metadata_lands_in_node_events(monkeypatch):
    _use(monkeypatch, RawModel(USAGE))
    events = _llm_events(_run())
    assert events, "node có gọi LLM phải mang llm_calls"
    total_in = sum(e["input_tokens"] for e in events)
    assert total_in == 1200 * sum(e["llm_calls"] for e in events)
    for e in events:
        assert e["model"] == "openrouter:google/gemma-3-4b-it:free"
        assert e["usage_estimated"] is False
        assert e["cost_usd"] == 0.0  # model :free
        assert len(e["prompt_version"]) == 10


def test_unknown_price_gives_no_cost_instead_of_a_guess(monkeypatch):
    _use(monkeypatch, RawModel(USAGE), name="openai/gpt-5.4-mini")
    events = _llm_events(_run())
    assert events and all("cost_usd" not in e for e in events)


def test_configured_price_is_applied(monkeypatch):
    _use(monkeypatch, RawModel(USAGE), name="vendor/model-x")
    monkeypatch.setattr(pricing, "_table", lambda: {"vendor/model-x": {"input_per_mtok": 1.0, "output_per_mtok": 4.0}})
    events = _llm_events(_run())
    calls = sum(e["llm_calls"] for e in events)
    assert sum(e["cost_usd"] for e in events) == pytest.approx(calls * (1200 * 1.0 + 80 * 4.0) / 1e6)


def test_missing_usage_is_estimated_and_flagged(monkeypatch):
    _use(monkeypatch, RawModel(None))
    events = _llm_events(_run())
    assert events and all(e["usage_estimated"] is True and e["input_tokens"] > 0 for e in events)


def test_parsing_error_falls_back_like_before(monkeypatch):
    try:
        IntakeProfile.model_validate({"age": "không phải số"})
    except ValidationError as exc:
        error = exc
    _use(monkeypatch, RawModel(USAGE, parsing_error=error))
    events = _run()
    assert any(e.get("llm_error_type") == "schema_error" for e in events)


def test_mock_agent_records_no_tokens():
    reply = MockAgent().navigate(message=MESSAGE, answers=[], intake=IntakeProfile(), history=[])
    assert not _llm_events(reply.trace_events)
    assert all("cost_usd" not in e for e in reply.trace_events)


def test_copilot_qa_gets_a_usage_event(monkeypatch):
    _use(monkeypatch, RawModel(USAGE))
    answer = ClinicalCopilot(use_llm=True, dense=False).ask("Bệnh nhân đặt lịch gì?", synthetic_record(), [])
    usage = [e for e in answer.trace_events if e.get("node") == "llm_usage"]
    assert usage and usage[0]["llm_calls"] == 1 and usage[0]["input_tokens"] == 1200


def test_events_carry_no_conversation_text(monkeypatch):
    _use(monkeypatch, RawModel(USAGE))
    for event in _run():
        for value in event.values():
            assert not (isinstance(value, str) and ("nhũ ảnh" in value or "50 tuổi" in value))


def test_usage_accumulates_and_marks_unknown_cost():
    usage = LLMUsage()
    usage.record("a:m", 10, 2, False, 0.001)
    usage.record("a:m", 5, 1, True, None)
    attrs = usage.attrs()
    assert attrs["llm_calls"] == 2 and attrs["input_tokens"] == 15 and attrs["usage_estimated"] is True
    assert "cost_usd" not in attrs
    with usage_scope() as scoped:
        assert scoped.calls == 0


class _HTTPError(Exception):
    def __init__(self, status_code: int) -> None:
        super().__init__("nội dung lỗi có thể chứa prompt — không được ghi")
        self.status_code = status_code


class FailingModel:
    def __init__(self, status_code: int) -> None:
        self.status_code = status_code

    def with_structured_output(self, schema: type, include_raw: bool = False) -> Any:
        status = self.status_code

        class _Bound:
            def invoke(self, _messages: Any) -> Any:
                raise _HTTPError(status)

        return _Bound()


def test_failed_call_records_http_status_and_class_but_not_message(monkeypatch):
    """C-7: lỗi `unknown` (vd. HTTP 418) phải để lại mã HTTP + tên lớp trên event, không có thông báo lỗi."""
    _use(monkeypatch, FailingModel(418))
    events = _run()
    failed = [e for e in events if e.get("llm_error_type")]
    assert failed and all(e["llm_error_type"] == "unknown" for e in failed)
    assert all(e["llm_error_status"] == 418 and e["llm_error_class"] == "_HTTPError" for e in failed)
    assert "nội dung lỗi" not in str(events)
