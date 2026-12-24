"""O3 — sức khoẻ LLM và cảnh báo.

Hai nguồn tín hiệu:
- **Thụ động (miễn phí)**: `agent_runs.fallback_reason` của các lượt gần đây. Không tốn lời gọi nào.
- **Chủ động (tốn 1 lời gọi)**: `probe()` gọi model một lần (lúc khởi động, hoặc bác sĩ bấm kiểm tra). Kết quả được
  cache; `/health/llm` công khai KHÔNG bao giờ tự gọi model (gói free chỉ 50 lượt/ngày).

Cảnh báo chỉ mang mã, mức độ và câu mô tả — không có nội dung hội thoại/hồ sơ. Kênh: log + dashboard; webhook tuỳ
chọn qua `ALERT_WEBHOOK_URL` (Q6).
"""

from __future__ import annotations

import json
import logging
import threading
import urllib.request
from dataclasses import asdict, dataclass
from datetime import UTC, datetime, timedelta
from time import monotonic

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.models import AgentRun

log = logging.getLogger(__name__)

# Lỗi cấu hình/provider: không tự hết, cần người xử lý ngay.
CRITICAL_KINDS = frozenset({"model_missing", "auth_error"})


@dataclass
class ProbeResult:
    status: str  # ok | down | mock
    model: str
    checked_at: str
    error_kind: str | None = None
    latency_ms: float | None = None


_lock = threading.Lock()
_last_probe: ProbeResult | None = None
_notified: set[str] = set()


def _now() -> datetime:
    return datetime.now(UTC)


def _model_name() -> str:
    from ai_core.llm import current_model

    provider, model = current_model()
    return f"{provider}:{model}"


def last_probe() -> ProbeResult | None:
    return _last_probe


def reset() -> None:
    """Cho test."""
    global _last_probe
    with _lock:
        _last_probe = None
        _notified.clear()


def probe(force: bool = False) -> ProbeResult:
    """Gọi model một lần (preflight của llm_smoke). Cache `llm_probe_ttl_seconds`; mock → không gọi."""
    global _last_probe
    if settings.use_mock_agent:
        return ProbeResult(status="mock", model="mock", checked_at=_now().isoformat())
    with _lock:
        cached = _last_probe
        if cached and not force:
            age = (_now() - datetime.fromisoformat(cached.checked_at)).total_seconds()
            if age < settings.llm_probe_ttl_seconds:
                return cached
        from ai_core.llm_smoke import PreflightError, preflight

        started = monotonic()
        try:
            preflight()
            result = ProbeResult(status="ok", model=_model_name(), checked_at=_now().isoformat())
        except PreflightError as exc:
            result = ProbeResult(status="down", model=_model_name(), checked_at=_now().isoformat(), error_kind=exc.kind)
            log.warning("llm_probe_failed model=%s kind=%s", result.model, exc.kind)
        result.latency_ms = round((monotonic() - started) * 1000, 1)
        _last_probe = result
        return result


def probe_in_background() -> None:
    if settings.use_mock_agent or not settings.llm_probe_on_startup:
        return
    threading.Thread(target=lambda: _safe(probe), name="llm-probe", daemon=True).start()


def _safe(fn) -> None:
    try:
        fn()
    except Exception:  # noqa: BLE001 — health check không được làm sập app
        log.exception("llm_probe_crashed")


def recent_window(db: Session, minutes: int | None = None) -> dict:
    """Thống kê lỗi LLM trong cửa sổ gần đây và 24 giờ trước đó (để phát hiện tăng bất thường)."""
    minutes = minutes or settings.alert_window_minutes
    now = _now()
    since_baseline = now - timedelta(hours=24, minutes=minutes)
    rows = db.execute(
        select(AgentRun.created_at, AgentRun.fallback_reason, AgentRun.llm_calls).where(
            AgentRun.created_at >= since_baseline
        )
    ).all()
    cutoff = now - timedelta(minutes=minutes)

    def _aware(ts: datetime) -> datetime:
        return ts if ts.tzinfo else ts.replace(tzinfo=UTC)

    recent = [r for r in rows if _aware(r.created_at) >= cutoff]
    baseline = [r for r in rows if _aware(r.created_at) < cutoff]
    by_reason: dict[str, int] = {}
    for r in recent:
        if r.fallback_reason:
            by_reason[r.fallback_reason] = by_reason.get(r.fallback_reason, 0) + 1
    # Lượt có cơ hội gọi LLM = gọi được ít nhất 1 lần hoặc rơi về fallback vì lỗi LLM.
    attempted = [r for r in recent if r.llm_calls or r.fallback_reason]
    base_attempted = [r for r in baseline if r.llm_calls or r.fallback_reason]
    return {
        "window_minutes": minutes,
        "runs": len(recent),
        "llm_attempts": len(attempted),
        "llm_errors": sum(by_reason.values()),
        "errors_by_reason": by_reason,
        "error_rate": round(sum(by_reason.values()) / len(attempted), 3) if attempted else 0.0,
        "baseline_error_rate": (
            round(sum(1 for r in base_attempted if r.fallback_reason) / len(base_attempted), 3)
            if base_attempted
            else None
        ),
    }


def _index_stale() -> bool:
    """V1: index_version ≠ corpus_version (đọc từ ai_core.versions, có cache). Không có index → không cảnh báo."""
    from ai_core.versions import versions

    return versions().get("index_stale") is True


def red_flag_semantic_status() -> str:
    """C-4: trạng thái lớp red-flag ngữ nghĩa trong tiến trình này: off | not_loaded | on | unavailable.

    Không kích hoạt tải model. `unavailable` = bật nhưng không nạp được model embedding → red-flag chỉ còn luật.
    """
    try:
        from ai_core.tools.semantic_red_flag import detector_status

        return detector_status()
    except Exception:  # noqa: BLE001 — health check không được làm sập app
        log.exception("red_flag_semantic_status_failed")
        return "unavailable"


def compute_alerts(db: Session) -> list[dict]:
    window = recent_window(db)
    alerts: list[dict] = []
    if red_flag_semantic_status() == "unavailable":
        alerts.append(
            {
                "code": "red_flag_semantic_unavailable",
                "severity": "warning",
                "message": "Lớp phát hiện red-flag theo ngữ nghĩa không chạy được (thiếu model embedding local); "
                "red-flag đang chỉ dựa vào luật, dễ lọt cách diễn đạt mới.",
            }
        )
    probe_result = _last_probe
    if probe_result and probe_result.status == "down":
        severity = "critical" if probe_result.error_kind in CRITICAL_KINDS else "warning"
        alerts.append(
            {
                "code": f"probe_{probe_result.error_kind}",
                "severity": severity,
                "message": f"Kiểm tra model {probe_result.model} thất bại ({probe_result.error_kind}); "
                "agent đang trả lời bằng câu mẫu.",
            }
        )
    for kind in sorted(CRITICAL_KINDS & window["errors_by_reason"].keys()):
        alerts.append(
            {
                "code": f"runs_{kind}",
                "severity": "critical",
                "message": f"{window['errors_by_reason'][kind]} lượt trong {window['window_minutes']} phút qua "
                f"rơi về câu mẫu vì {kind}.",
            }
        )
    if _index_stale():
        alerts.append(
            {
                "code": "index_stale",
                "severity": "warning",
                "message": "Index truy xuất cũ hơn kho guideline (chưa chạy lại ingest): trích dẫn có thể theo bản cũ.",
            }
        )
    attempts, rate, base = window["llm_attempts"], window["error_rate"], window["baseline_error_rate"]
    if attempts >= settings.alert_min_runs and rate > settings.alert_error_rate:
        alerts.append(
            {
                "code": "llm_error_rate_high",
                "severity": "warning",
                "message": f"Tỉ lệ lỗi LLM {rate:.0%} trong {window['window_minutes']} phút qua "
                f"(ngưỡng {settings.alert_error_rate:.0%}).",
            }
        )
    elif attempts >= settings.alert_min_runs and base is not None and rate >= max(2 * base, 0.1):
        alerts.append(
            {
                "code": "llm_error_rate_spike",
                "severity": "warning",
                "message": f"Tỉ lệ lỗi LLM tăng bất thường: {rate:.0%} so với {base:.0%} trong 24 giờ trước.",
            }
        )
    return alerts


def notify_new_alerts(db: Session) -> list[dict]:
    """Ghi log (và webhook nếu cấu hình) cho cảnh báo MỚI xuất hiện; cảnh báo đã hết thì cho phép báo lại sau."""
    alerts = compute_alerts(db)
    codes = {a["code"] for a in alerts}
    fresh = [a for a in alerts if a["code"] not in _notified]
    _notified.intersection_update(codes)
    for alert in fresh:
        _notified.add(alert["code"])
        log.warning("llm_alert code=%s severity=%s %s", alert["code"], alert["severity"], alert["message"])
        if settings.alert_webhook_url:
            _post_webhook(alert)
    return fresh


def _post_webhook(alert: dict) -> None:
    body = json.dumps({"source": "oncoscreen", **alert}, ensure_ascii=False).encode("utf-8")
    request = urllib.request.Request(
        settings.alert_webhook_url, data=body, headers={"Content-Type": "application/json"}, method="POST"
    )
    try:
        urllib.request.urlopen(request, timeout=5).close()  # noqa: S310 — URL do quản trị cấu hình
    except Exception as exc:  # noqa: BLE001
        log.warning("alert_webhook_failed error_type=%s", type(exc).__name__)


def health(db: Session) -> dict:
    """Trạng thái công khai — không gọi model. `status`: ok | degraded | down | mock | unknown."""
    if settings.use_mock_agent:
        return {
            "status": "mock",
            "model": "mock",
            "last_probe": None,
            "recent": recent_window(db),
            "alerts": [],
            "safety": {"red_flag_semantic": red_flag_semantic_status()},
        }
    alerts = compute_alerts(db)
    probe_result = _last_probe
    if any(a["severity"] == "critical" for a in alerts):
        status = "down"
    elif alerts:
        status = "degraded"
    elif probe_result is None and not recent_window(db)["llm_attempts"]:
        status = "unknown"
    else:
        status = "ok"
    return {
        "status": status,
        "model": _model_name(),
        "last_probe": asdict(probe_result) if probe_result else None,
        "recent": recent_window(db),
        "alerts": alerts,
        "safety": {"red_flag_semantic": red_flag_semantic_status()},
    }
