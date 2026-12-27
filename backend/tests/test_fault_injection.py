"""R1 — lỗi provider LLM đi xuyên qua backend: client nhận câu trả lời mẫu (200), không lộ chi tiết lỗi;
agent_runs ghi nhãn lỗi trong events để đếm/cảnh báo (O3) mà không cần thêm cột."""

from __future__ import annotations

from sqlalchemy import select

from app.database import SessionLocal
from app.models import AgentRun
from tests.conftest import say, start_consultation

SECRET = "SECRET-provider-detail-7f3a"


class _ModelRemoved(Exception):
    """Giống openai.NotFoundError: lỗi HTTP 404 khi model miễn phí bị gỡ."""

    status_code = 404


class _BrokenModel:
    def with_structured_output(self, _schema):
        return self

    def invoke(self, _messages):
        raise _ModelRemoved(SECRET)


def _use_real_agent_with_broken_provider(monkeypatch):
    from ai_core.api import Agent

    from app.services import agent_service

    agent = Agent(use_llm=True, dense=False)
    monkeypatch.setattr(agent_service, "_agent", lambda: agent)
    monkeypatch.setattr("ai_core.llm.get_chat_model", lambda: _BrokenModel())


def _runs() -> list[AgentRun]:
    with SessionLocal() as db:
        return list(db.scalars(select(AgentRun).where(AgentRun.agent == "navigator")))


def test_removed_model_falls_back_and_is_labelled(client, monkeypatch):
    _use_real_agent_with_broken_provider(monkeypatch)
    cid, headers = start_consultation(client)
    body = say(client, cid, headers, "Tôi là nữ 50 tuổi, chụp nhũ ảnh bao lâu một lần?")
    reply = body["last_reply"]
    assert reply["reply"].strip() and reply["disclaimer"]
    assert SECRET not in str(body)
    runs = _runs()
    assert runs and runs[-1].guard_blocked and runs[-1].generator == "template_fallback"
    assert any(e.get("llm_error_type") == "model_missing" for e in runs[-1].events)


def test_red_flag_still_routes_urgent_when_provider_is_down(client, monkeypatch):
    _use_real_agent_with_broken_provider(monkeypatch)
    cid, headers = start_consultation(client)
    reply = say(client, cid, headers, "Tôi đi ngoài ra máu mấy tuần nay")["last_reply"]
    assert reply["red_flag"]["detected"] and reply["next_action"] == "urgent_care"
    assert SECRET not in str(reply)
