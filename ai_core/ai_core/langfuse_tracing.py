"""Xuất trace của agent sang Langfuse (https://langfuse.com) — tuỳ chọn, bật khi có LANGFUSE_PUBLIC_KEY/SECRET_KEY.

Cấu trúc một trace trên Langfuse:

    navigator (agent)                         ← một lượt chạy; tag outcome/reason/stage, score llm_accepted
    ├─ input_guard     (guardrail)            ← mỗi node LangGraph là một observation, metadata = thuộc tính node
    ├─ update_intake   (tool)
    │   └─ ChatOpenAI  (generation)           ← lời gọi LLM: prompt, output, token, độ trễ (LangChain callback)
    ├─ eligibility     (tool)
    ├─ retrieve        (retriever)            ← top_docs, source_count, bộ lọc
    ├─ respond         (chain)  level=WARNING khi output bị guard loại, status_message = phần cần sửa
    │   └─ ChatOpenAI  (generation)
    └─ triage          (tool)

Trace ID trên Langfuse sinh tất định từ trace_id nội bộ (`nav-…`) → tra từ bảng `agent_runs` sang Langfuse được.

Quyền riêng tư (S5): mặc định `LANGFUSE_CAPTURE_CONTENT=false` — mọi prompt/output dài bị che trước khi rời máy,
chỉ còn metadata (tên node, số nguồn, mã guard, token, độ trễ). Chỉ bật capture khi dùng dữ liệu giả lập
(eval, demo) hoặc Langfuse tự host trong hạ tầng bệnh viện.

Không có package `langfuse` hoặc không có key → mọi hàm là no-op, agent chạy y như cũ.
"""

from __future__ import annotations

import logging
from collections.abc import Iterator
from contextlib import contextmanager, nullcontext
from contextvars import ContextVar
from functools import lru_cache
from typing import Any

from ai_core.config import settings

logger = logging.getLogger(__name__)

REDACTED = "[ẩn nội dung — LANGFUSE_CAPTURE_CONTENT=false]"
_MAX_META_STR = 300

# Kiểu observation theo node → Langfuse hiển thị icon/lọc theo loại bước.
# guard "pass_unverified": mức độ chắc chắn < 5, người dùng chọn bỏ kiểm nguồn/con số — không phải lỗi
PASS_GUARDS = frozenset({"pass", "pass_clarify", "pass_unverified"})

NODE_TYPES: dict[str, str] = {
    "input_guard": "guardrail",
    "update_intake": "tool",
    "eligibility": "tool",
    "retrieve": "retriever",
    "respond": "chain",
    "triage": "tool",
    "load_record": "tool",
    "draft_brief": "chain",
    "draft_plan": "chain",
}


def _mask(*, data: Any, **_: Any) -> Any:
    """Giữ metadata dạng phẳng (số, cờ, chuỗi ngắn); che mọi nội dung văn bản/hội thoại."""
    if data is None or isinstance(data, (bool, int, float)):
        return data
    if isinstance(data, str):
        # Chuỗi đứng riêng là input/output (tin nhắn, câu trả lời) → che; chỉ giữ mã ngắn không khoảng trắng.
        return data if len(data) <= 64 and not any(c.isspace() for c in data) else REDACTED
    if isinstance(data, dict) and all(
        v is None or isinstance(v, (bool, int, float)) or (isinstance(v, str) and len(v) <= _MAX_META_STR)
        for v in data.values()
    ):
        return data
    return REDACTED


@lru_cache(maxsize=1)
def client() -> Any | None:
    """Langfuse client dùng chung; None nếu chưa cấu hình/thiếu package."""
    if not (settings.langfuse_public_key and settings.langfuse_secret_key) or not settings.langfuse_enabled:
        return None
    try:
        from langfuse import Langfuse
    except ImportError:
        logger.warning("langfuse_not_installed: pip install -e 'ai_core[langfuse]'")
        return None
    return Langfuse(
        public_key=settings.langfuse_public_key,
        secret_key=settings.langfuse_secret_key,
        base_url=settings.langfuse_base_url,
        environment=settings.langfuse_environment,
        mask=None if settings.langfuse_capture_content else _mask,
    )


def enabled() -> bool:
    return client() is not None


@lru_cache(maxsize=1)
def _callback_handler() -> Any | None:
    if not enabled():
        return None
    from langfuse.langchain import CallbackHandler

    return CallbackHandler(public_key=settings.langfuse_public_key)


def langchain_callbacks() -> list[Any]:
    """Callback gắn vào chat model: mọi lời gọi LLM thành `generation` lồng dưới node đang chạy."""
    handler = _callback_handler()
    return [handler] if handler is not None else []


# Phiên/người dùng do backend gắn (consultation_id, patient_id) — ContextVar nên an toàn theo request/thread.
_session: ContextVar[dict[str, str] | None] = ContextVar("ai_core_langfuse_session", default=None)


def _content(value: Any) -> Any:
    return value if settings.langfuse_capture_content else None


@contextmanager
def run(
    agent: str,
    trace_id: str,
    *,
    input_text: str | None = None,
    metadata: dict[str, Any] | None = None,
    session_id: str | None = None,
    user_id: str | None = None,
    tags: list[str] | None = None,
    scores: dict[str, float] | None = None,
) -> Iterator[Any]:
    """Observation gốc của một lượt chạy. Yield đối tượng có `.finish(events, output_text)`; no-op khi tắt."""
    lf = client()
    if lf is None:
        yield _NoopRun()
        return
    from langfuse import propagate_attributes

    from ai_core import tokens
    from ai_core.versions import versions

    meta = {"trace_id": trace_id, **versions(), **(metadata or {})}
    context = {"trace_id": lf.create_trace_id(seed=trace_id)}
    session_attrs = _session.get() or {}
    with (
        lf.start_as_current_observation(
            trace_context=context, name=agent, as_type="agent", input=_content(input_text), metadata=meta
        ) as span,
        propagate_attributes(
            trace_name=agent,
            session_id=session_id or session_attrs.get("session_id"),
            user_id=user_id or session_attrs.get("user_id"),
            version=meta["prompt_version"],
            metadata={k: str(v) for k, v in meta.items()},
        ),
        tokens.meter() as usage,
    ):
        yield _Run(span, agent, tags or [], scores or {}, usage)


def node(name: str, *, inputs: Any = None) -> Any:
    """Observation cho một node; dùng trong `observability.traced`."""
    lf = client()
    if lf is None:
        return nullcontext(None)
    return lf.start_as_current_observation(name=name, as_type=NODE_TYPES.get(name, "span"), input=_content(inputs))


def end_node(span: Any, event: dict[str, Any], *, outputs: Any = None) -> None:
    """Ghi thuộc tính node; node lỗi → ERROR, guard loại output → WARNING kèm phần cần sửa."""
    if span is None:
        return
    from ai_core.diagnostics import FIX_MAP

    level, status = "DEFAULT", None
    guard = event.get("guard")
    if event.get("status") == "error":
        level, status = "ERROR", f"{event.get('error_type')}"
    elif isinstance(guard, str) and guard not in PASS_GUARDS:
        level = "WARNING"
        status = f"{guard} → {FIX_MAP.get(guard, ('', guard))[1]}"
    try:
        span.update(output=_content(outputs), metadata=dict(event), level=level, status_message=status)
    except Exception:  # noqa: BLE001
        logger.exception("langfuse_node_update_failed")


class _NoopRun:
    def finish(self, events: list[dict], output_text: str | None = None) -> None:  # noqa: D401 — no-op
        return None


class _Run:
    def __init__(
        self,
        span: Any,
        agent: str,
        tags: list[str] | None = None,
        scores: dict[str, float] | None = None,
        usage: Any = None,
    ) -> None:
        self.span = span
        self.agent = agent
        self.tags = tags or []
        self.scores = scores or {}  # mỗi tên score = một cột trong bảng Traces của Langfuse (vd. certainty_level)
        self.usage = usage  # tokens.UsageMeter: token thật của mọi lời gọi LLM trong lượt

    def finish(self, events: list[dict], output_text: str | None = None) -> None:
        """Gắn kết luận chẩn đoán vào trace: tag để lọc, score để vẽ biểu đồ theo thời gian/phiên bản."""
        from ai_core.diagnostics import diagnose

        diag = diagnose(events)
        try:
            self.span.update(
                output=_content(output_text),
                metadata={
                    "outcome": diag.outcome,
                    "reason": diag.reason or "",
                    "stage": diag.stage or "",
                    "fix": diag.component or "",
                    "bottleneck": f"{diag.bottleneck} ({diag.bottleneck_share:.0%})" if diag.bottleneck else "",
                },
                level="WARNING" if diag.needs_attention else "DEFAULT",
                status_message=diag.hint if diag.needs_attention else None,
            )
            # Tag nằm trên observation gốc của trace → lọc "reason:ungrounded_number", "outcome:fallback"… trên UI.
            self.span._otel_span.set_attribute("langfuse.trace.tags", [f"agent:{self.agent}", *self.tags, *diag.tags()])
            self.span.score_trace(name="outcome", value=diag.outcome, data_type="CATEGORICAL")
            for name, value in {**self.scores, **context_scores(events, self.usage)}.items():
                self.span.score_trace(name=name, value=float(value), data_type="NUMERIC")
            if diag.outcome in {"llm_ok", "fallback", "abstain"}:
                self.span.score_trace(
                    name="llm_accepted", value=1.0 if diag.outcome == "llm_ok" else 0.0, data_type="BOOLEAN"
                )
        except Exception:  # noqa: BLE001
            logger.exception("langfuse_finish_failed")


CONTEXT_SCORE_KEYS = {
    "tok_prompt_est": "context_tokens_est",
    "tok_summary": "summary_tokens_est",
    "history_turns": "history_turns",
    "summarized_turns": "summarized_turns",
}


def context_scores(events: list[dict], usage: Any = None) -> dict[str, float]:
    """Score về context window của lượt: token thật (provider), token ước lượng của prompt/tóm tắt,
    số lượt giữ nguyên văn/đã tóm tắt."""
    out: dict[str, float] = dict(usage.scores()) if usage is not None and usage.calls else {}
    for key, name in CONTEXT_SCORE_KEYS.items():
        values = [e[key] for e in events if isinstance(e.get(key), (int, float)) and not isinstance(e.get(key), bool)]
        if values:
            out[name] = max(values)
    return out


@contextmanager
def session(session_id: str | None = None, user_id: str | None = None) -> Iterator[None]:
    """Backend bọc lời gọi agent để các trace cùng phiên tư vấn được nhóm lại trên Langfuse (Sessions)."""
    token = _session.set({k: v for k, v in {"session_id": session_id, "user_id": user_id}.items() if v})
    try:
        yield
    finally:
        _session.reset(token)


def flush() -> None:
    lf = client()
    if lf is not None:
        lf.flush()
