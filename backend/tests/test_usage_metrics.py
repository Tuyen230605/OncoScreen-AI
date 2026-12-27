"""O1/O3 — agent_runs gộp token/chi phí từ trace, metrics kinh tế, lý do fallback tách khỏi guard."""

from __future__ import annotations

from time import monotonic

import pytest
from sqlalchemy import create_engine, inspect, text

from app.database import SessionLocal
from app.models import AgentRun
from app.services import agent_service, metrics_service

LLM_NODE = {
    "node": "generate",
    "status": "ok",
    "llm_calls": 1,
    "input_tokens": 1000,
    "output_tokens": 100,
    "model": "openrouter:google/gemma-3-4b-it:free",
    "prompt_version": "2bdb53cf22",
    "usage_estimated": False,
    "cost_usd": 0.0,
}


def test_summarize_usage_sums_llm_nodes():
    events = [{"node": "safety", "status": "ok"}, LLM_NODE, LLM_NODE | {"node": "extract", "input_tokens": 500}]
    out = agent_service.summarize_usage(events)
    assert out["llm_calls"] == 2 and out["input_tokens"] == 1500 and out["output_tokens"] == 200
    assert out["model"] == LLM_NODE["model"] and out["prompt_version"] == "2bdb53cf22"
    assert out["cost_usd"] == 0.0 and out["usage_estimated"] is False and out["fallback_reason"] is None


def test_unknown_price_in_one_node_makes_run_cost_unknown():
    unpriced = {k: v for k, v in LLM_NODE.items() if k != "cost_usd"}
    assert agent_service.summarize_usage([LLM_NODE | {"cost_usd": 0.002}, unpriced])["cost_usd"] is None


def test_no_llm_call_records_nothing_but_fallback_reason():
    events = [{"node": "generate", "status": "fallback", "guard": "llm_error", "llm_error_type": "model_missing"}]
    assert agent_service.summarize_usage(events) == {"fallback_reason": "model_missing"}
    assert agent_service.summarize_usage([{"node": "respond", "status": "ok"}]) == {"fallback_reason": None}


def _record(events: list[dict], **kw) -> None:
    with SessionLocal() as db:
        agent_service.record_run(db, "navigator", trace_id="t", events=events, started=monotonic(), **kw)
        db.commit()


def test_record_run_persists_usage_columns():
    _record([LLM_NODE | {"cost_usd": 0.0012, "generator": "llm"}], consultation_id="c1")
    with SessionLocal() as db:
        run = db.query(AgentRun).one()
    assert (run.llm_calls, run.input_tokens, run.output_tokens) == (1, 1000, 100)
    assert run.cost_usd == pytest.approx(0.0012) and run.model.endswith(":free") and run.fallback_reason is None


def test_economics_metrics():
    priced = LLM_NODE | {"cost_usd": 0.01, "generator": "llm"}
    _record([priced], consultation_id="c1")
    _record([priced], consultation_id="c1")  # cùng hành trình
    _record([priced], patient_id=None, consultation_id="c2")
    _record(
        [{"node": "generate", "status": "fallback", "generator": "template_fallback", "llm_error_type": "timeout"}],
        consultation_id="c3",
    )
    with SessionLocal() as db:
        m = metrics_service.metrics(db)
    assert m.agent_runs == 4 and m.llm_runs == 3
    assert m.cost_usd_total == pytest.approx(0.03) and m.cost_known_ratio == 1.0
    assert m.cost_per_request == pytest.approx(0.0075)
    assert m.cost_per_successful_task == pytest.approx(0.01)  # lượt timeout không tính là thành công
    assert m.cost_per_patient_journey == pytest.approx(0.01)  # 3 hành trình c1, c2, c3
    assert m.tokens_per_request_p50 == 1100.0 and m.llm_calls_per_request == 0.75
    assert m.llm_error_rate == 0.25 and m.llm_errors_by_reason == {"timeout": 1}


def test_unknown_cost_is_reported_not_guessed():
    unpriced = {k: v for k, v in LLM_NODE.items() if k != "cost_usd"}
    _record([unpriced])
    _record([LLM_NODE | {"cost_usd": 0.02}])
    with SessionLocal() as db:
        m = metrics_service.metrics(db)
    assert m.cost_usd_total == pytest.approx(0.02) and m.cost_known_ratio == 0.5


def test_sqlite_dev_db_gets_new_nullable_columns(tmp_path, monkeypatch):
    """DB dev tạo trước O1 (thiếu cột) → init_db thêm cột nullable còn thiếu, không mất dữ liệu."""
    from app import database

    engine = create_engine(f"sqlite:///{tmp_path / 'old.db'}")
    with engine.begin() as conn:
        conn.execute(text("CREATE TABLE agent_runs (id VARCHAR(36) PRIMARY KEY, agent VARCHAR(32))"))
        conn.execute(text("INSERT INTO agent_runs (id, agent) VALUES ('x', 'navigator')"))
    monkeypatch.setattr(database, "engine", engine)
    database._add_missing_nullable_columns()
    columns = {c["name"] for c in inspect(engine).get_columns("agent_runs")}
    assert {"cost_usd", "llm_calls", "fallback_reason", "model"} <= columns
    with engine.connect() as conn:
        assert conn.execute(text("SELECT agent FROM agent_runs")).scalar() == "navigator"


def test_persisted_trace_has_no_conversation_text(client):
    """O2: trace lưu ở agent_runs (bác sĩ xem) chỉ có metadata — không có câu người dùng hay câu trả lời."""
    from tests.conftest import say, start_consultation

    cid, headers = start_consultation(client)
    message = "Tôi là nữ 45 tuổi, mẹ tôi bị ung thư vú. Tôi nên tầm soát gì?"
    reply = say(client, cid, headers, message)["last_reply"]["reply"]
    with SessionLocal() as db:
        run = db.query(AgentRun).one()
    for event in run.events:
        for value in event.values():
            if isinstance(value, str) and value:  # chuỗi rỗng = thuộc tính không có giá trị (vd. llm_dropped)
                assert value not in message and "ung thư vú" not in value and value not in reply[:40]
    assert run.llm_calls is None and run.cost_usd is None  # MockAgent: không gọi LLM, không ghi chi phí
