"""O3 — /health/llm, probe có cache, cảnh báo từ agent_runs, webhook chỉ báo cảnh báo mới."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from app.config import settings
from app.database import SessionLocal
from app.models import AgentRun
from app.services import llm_health
from tests.conftest import API, register_and_login


@pytest.fixture(autouse=True)
def _reset():
    llm_health.reset()
    yield
    llm_health.reset()


@pytest.fixture()
def real_mode(monkeypatch):
    monkeypatch.setattr(settings, "use_mock_agent", False)


def _runs(reasons: list[str | None], minutes_ago: float = 1.0) -> None:
    at = datetime.now(UTC) - timedelta(minutes=minutes_ago)
    with SessionLocal() as db:
        for i, reason in enumerate(reasons):
            db.add(
                AgentRun(
                    agent="navigator",
                    trace_id=f"t{i}",
                    latency_ms=1.0,
                    events=[],
                    llm_calls=None if reason else 1,
                    fallback_reason=reason,
                    created_at=at,
                )
            )
        db.commit()


def _fake_preflight(monkeypatch, kind: str | None, calls: list) -> None:
    from ai_core import llm_smoke

    def preflight(model=None):
        calls.append(1)
        if kind:
            raise llm_smoke.PreflightError(kind, "x")

    monkeypatch.setattr(llm_smoke, "preflight", preflight)


def test_mock_mode_never_calls_model(client, monkeypatch):
    calls: list = []
    _fake_preflight(monkeypatch, None, calls)
    body = client.get(f"{API}/health/llm").json()
    assert body["status"] == "mock" and body["alerts"] == [] and not calls


def test_public_health_does_not_probe(client, real_mode, monkeypatch):
    calls: list = []
    _fake_preflight(monkeypatch, None, calls)
    body = client.get(f"{API}/health/llm").json()
    assert body["status"] == "unknown" and body["last_probe"] is None and not calls


def test_probe_is_cached(real_mode, monkeypatch):
    calls: list = []
    _fake_preflight(monkeypatch, None, calls)
    assert llm_health.probe().status == "ok"
    llm_health.probe()
    assert len(calls) == 1
    llm_health.probe(force=True)
    assert len(calls) == 2


def test_removed_model_is_critical(client, real_mode, monkeypatch):
    """Sự cố cũ: model free bị gỡ → hệ thống âm thầm trả câu mẫu. Giờ phải hiện 'down' + cảnh báo critical."""
    _fake_preflight(monkeypatch, "model_missing", [])
    doctor = register_and_login(client, "bs.health@example.com", role="doctor")
    body = client.post(f"{API}/doctor/llm-probe", headers=doctor).json()
    assert body["status"] == "down" and body["last_probe"]["error_kind"] == "model_missing"
    assert body["alerts"][0]["severity"] == "critical"
    metrics = client.get(f"{API}/doctor/metrics", headers=doctor).json()
    assert any(a["code"] == "probe_model_missing" for a in metrics["alerts"])


def test_probe_endpoint_requires_doctor(client):
    patient = register_and_login(client, "bn.health@example.com")
    assert client.post(f"{API}/doctor/llm-probe", headers=patient).status_code == 403


def test_recent_model_missing_runs_raise_critical_alert(real_mode):
    _runs(["model_missing"] + [None] * 9)
    with SessionLocal() as db:
        alerts = llm_health.compute_alerts(db)
    assert [a["code"] for a in alerts] == ["runs_model_missing"] and alerts[0]["severity"] == "critical"


def test_error_rate_threshold_needs_enough_runs(real_mode):
    _runs(["timeout"] * 3)  # 3 < alert_min_runs: chưa đủ để kết luận
    with SessionLocal() as db:
        assert llm_health.compute_alerts(db) == []
    _runs(["timeout"] * 2 + [None] * 3)
    with SessionLocal() as db:
        codes = [a["code"] for a in llm_health.compute_alerts(db)]
    assert codes == ["llm_error_rate_high"]  # 5/8 lượt lỗi


def test_spike_against_baseline(real_mode, monkeypatch):
    monkeypatch.setattr(settings, "alert_error_rate", 0.5)
    _runs(["timeout"] + [None] * 19, minutes_ago=600)  # 24h trước: 5%
    _runs(["rate_limited"] * 2 + [None] * 8)  # gần đây: 20% (< ngưỡng 50%, nhưng ≥ 2× nền)
    with SessionLocal() as db:
        assert [a["code"] for a in llm_health.compute_alerts(db)] == ["llm_error_rate_spike"]


def test_old_errors_outside_window_do_not_alert(real_mode):
    _runs(["model_missing"] * 5, minutes_ago=180)
    with SessionLocal() as db:
        assert llm_health.compute_alerts(db) == []


def test_notify_only_new_alerts_and_webhook_carries_no_content(real_mode, monkeypatch):
    sent: list[bytes] = []

    class _Resp:
        def close(self):
            pass

    def fake_urlopen(request, timeout):
        sent.append(request.data)
        return _Resp()

    monkeypatch.setattr(settings, "alert_webhook_url", "https://hooks.example.test/x")
    monkeypatch.setattr(llm_health.urllib.request, "urlopen", fake_urlopen)
    _runs(["auth_error"] + [None] * 9)
    with SessionLocal() as db:
        assert len(llm_health.notify_new_alerts(db)) == 1
        assert llm_health.notify_new_alerts(db) == []  # cùng cảnh báo: không báo lại
    assert len(sent) == 1
    payload = sent[0].decode("utf-8")
    assert '"code": "runs_auth_error"' in payload and "trace" not in payload


def test_scheduler_check_alerts_runs_without_model(real_mode, monkeypatch):
    from app.services import scheduler

    calls: list = []
    _fake_preflight(monkeypatch, None, calls)
    _runs(["model_missing"] + [None] * 9)
    assert scheduler.check_alerts() == 1 and not calls


def test_stale_index_raises_warning(monkeypatch):
    """V1: quên chạy lại ingest sau khi sửa guideline → cảnh báo (kể cả ở chế độ mock: RAG vẫn dùng index)."""
    monkeypatch.setattr(llm_health, "_index_stale", lambda: True)
    with SessionLocal() as db:
        alerts = llm_health.compute_alerts(db)
    assert [a["code"] for a in alerts] == ["index_stale"] and alerts[0]["severity"] == "warning"


@pytest.mark.parametrize("state", ["off", "not_loaded", "on"])
def test_semantic_red_flag_state_is_reported_without_alert(client, real_mode, monkeypatch, state):
    monkeypatch.setattr("ai_core.tools.semantic_red_flag.detector_status", lambda: state)
    body = client.get(f"{API}/health/llm").json()
    assert body["safety"] == {"red_flag_semantic": state}
    assert not any(a["code"] == "red_flag_semantic_unavailable" for a in body["alerts"])


def test_semantic_red_flag_unavailable_raises_warning_on_health_and_metrics(client, real_mode, monkeypatch):
    """C-4: bật nhưng thiếu model embedding → red-flag chỉ còn luật: phải hiện trên health và dashboard."""
    monkeypatch.setattr("ai_core.tools.semantic_red_flag.detector_status", lambda: "unavailable")
    body = client.get(f"{API}/health/llm").json()
    assert body["safety"]["red_flag_semantic"] == "unavailable" and body["status"] == "degraded"
    alert = next(a for a in body["alerts"] if a["code"] == "red_flag_semantic_unavailable")
    assert alert["severity"] == "warning"
    headers = register_and_login(client, "bs-c4@example.com", role="doctor")
    metrics = client.get(f"{API}/doctor/metrics", headers=headers).json()
    assert metrics["red_flag_semantic"] == "unavailable"
    assert any(a["code"] == "red_flag_semantic_unavailable" for a in metrics["alerts"])


def test_semantic_status_error_is_treated_as_unavailable(monkeypatch):
    def boom():
        raise RuntimeError("x")

    monkeypatch.setattr("ai_core.tools.semantic_red_flag.detector_status", boom)
    assert llm_health.red_flag_semantic_status() == "unavailable"


def test_mock_mode_still_reports_semantic_state(client, monkeypatch):
    monkeypatch.setattr("ai_core.tools.semantic_red_flag.detector_status", lambda: "on")
    assert client.get(f"{API}/health/llm").json()["safety"] == {"red_flag_semantic": "on"}
