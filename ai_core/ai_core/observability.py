"""Tracing nhẹ cho agent: mỗi lượt chạy có trace_id, mỗi bước (node) ghi một event có thời lượng/trạng thái/thuộc tính.

Nguyên tắc: event chỉ chứa metadata (tên node, trạng thái, số nguồn, cờ guardrail…), KHÔNG chứa nội dung hội thoại,
hồ sơ hay API key. Event được ghi log JSON (logger `ai_core.trace`), đẩy tới các sink đăng ký thêm qua `add_sink`,
và — khi cấu hình Langfuse — mỗi node thành một observation trên Langfuse (`ai_core.langfuse_tracing`).

Thuộc tính chung do wrapper tự thêm:
- `duration_ms`: tổng thời gian node; `llm_ms`: phần thời gian nằm trong lời gọi LLM (đo bằng `llm_timer`).
  `duration_ms - llm_ms` lớn → chậm do code/truy xuất, không phải do model.
"""

from __future__ import annotations

import json
import logging
import uuid
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from time import monotonic
from typing import Any

from pydantic import BaseModel
from pydantic_core import to_jsonable_python

from ai_core import langfuse_tracing
from ai_core.config import settings
from ai_core.schemas import TraceEvent
from ai_core.usage import usage_scope

logger = logging.getLogger("ai_core.trace")
Sink = Callable[[str, str, TraceEvent], None]  # (agent, trace_id, event)
_sinks: list[Sink] = []


def add_sink(sink: Sink) -> None:
    _sinks.append(sink)


def new_trace_id(prefix: str) -> str:
    return f"{prefix}-{uuid.uuid4().hex[:12]}"


def emit(agent: str, trace_id: str, event: TraceEvent) -> None:
    logger.info(json.dumps({"agent": agent, "trace_id": trace_id, **event}, ensure_ascii=False))
    for sink in _sinks:
        try:
            sink(agent, trace_id, event)
        except Exception:  # noqa: BLE001 — sink lỗi không được làm hỏng luồng chính
            logger.exception("trace_sink_failed")


def error_attrs(exc: BaseException) -> dict[str, str | int]:
    """Thuộc tính lỗi cho trace: loại exception + mã HTTP nếu có (429 rate limit, 404 model bị gỡ, 401 sai key).

    Không ghi thông điệp lỗi (có thể chứa dữ liệu đầu vào hoặc một phần key)."""
    attrs: dict[str, str | int] = {"error_type": type(exc).__name__}
    status = getattr(exc, "status_code", None) or getattr(getattr(exc, "response", None), "status_code", None)
    if isinstance(status, int):
        attrs["status_code"] = status
    return attrs


_LLM_MS: ContextVar[list[float] | None] = ContextVar("ai_core_llm_ms", default=None)


@contextmanager
def llm_timer() -> Iterator[None]:
    """Bọc lời gọi LLM trong một node: thời gian được cộng vào `llm_ms` của node đó."""
    start = monotonic()
    try:
        yield
    finally:
        bucket = _LLM_MS.get()
        if bucket is not None:
            bucket.append((monotonic() - start) * 1000)


@contextmanager
def measure_llm() -> Iterator[list[float]]:
    """Mở vùng đo `llm_ms` (dùng cho các luồng không phải node LangGraph, vd. Copilot hỏi đáp)."""
    bucket: list[float] = []
    token = _LLM_MS.set(bucket)
    try:
        yield bucket
    finally:
        _LLM_MS.reset(token)


_node_inspection: ContextVar[list[dict[str, Any]] | None] = ContextVar("ai_core_node_inspection", default=None)


@contextmanager
def inspect_nodes() -> Iterator[list[dict[str, Any]]]:
    """Chụp input/output trong bộ nhớ cho đúng lượt debug gọi từ CLI."""
    snapshots: list[dict[str, Any]] = []
    token = _node_inspection.set(snapshots)
    try:
        yield snapshots
    finally:
        _node_inspection.reset(token)


def _snapshot(value: Any) -> Any:
    """Giữ cấu trúc JSON và giới hạn văn bản, danh sách hồ sơ dài trong trace."""
    if isinstance(value, BaseModel):
        return _snapshot(dict(value))
    if isinstance(value, dict):
        return {key: _snapshot(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        items = [_snapshot(item) for item in value[:40]]
        if len(value) > 40:
            items.append({"omitted_items": len(value) - 40})
        return items
    if isinstance(value, str) and len(value) > 4000:
        return value[:4000] + " [đã cắt bớt]"
    return to_jsonable_python(value, fallback=lambda item: type(item).__name__)


def traced(
    agent: str, name: str, fn: Callable[[dict], dict], *, inputs: tuple[str, ...]
) -> Callable[[dict], dict]:
    """Ghi input được chọn và phần state do node trả về khi bật chế độ kiểm tra."""

    def run(state: dict) -> dict:
        start = monotonic()
        inspection = _node_inspection.get()
        capture = inspection is not None or (settings.langfuse_capture_content and langfuse_tracing.enabled())
        node_input = _snapshot({key: state[key] for key in inputs if key in state}) if capture else None
        with langfuse_tracing.node(name, inputs=node_input) as span, measure_llm() as llm_ms:
            try:
                with usage_scope() as usage:  # O1: node có gọi LLM → event mang token, model, chi phí
                    output = fn(state)
            except Exception as exc:
                event: TraceEvent = {
                    "node": name,
                    "status": "error",
                    "error_type": type(exc).__name__,
                    "duration_ms": round((monotonic() - start) * 1000),
                }
                if inspection is not None:
                    inspection.append({"trace_id": state.get("trace_id"), **event, "input": node_input, "output": None})
                langfuse_tracing.end_node(span, event)
                emit(agent, state.get("trace_id", "?"), event)
                raise
            attrs: dict[str, Any] = {**(output.pop("trace_attrs", None) or {}), **usage.attrs()}
            details = output.pop("trace_details", None)
            event = {"node": name, "status": "ok", "duration_ms": round((monotonic() - start) * 1000)}
            if llm_ms:
                event["llm_ms"] = round(sum(llm_ms))
            event.update({k: v for k, v in attrs.items() if isinstance(v, (str, int, float, bool))})
            node_output = _snapshot(output) if capture else None
            if details and node_output is not None:
                node_output["details"] = _snapshot(details)
            if inspection is not None:
                inspection.append({
                    "trace_id": state.get("trace_id"), **event, "input": node_input, "output": node_output,
                })
            langfuse_tracing.end_node(span, event, outputs=node_output)
        emit(agent, state.get("trace_id", "?"), event)
        return {**output, "trace_events": [*state.get("trace_events", []), event]}

    return run
