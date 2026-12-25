"""O1 — đếm lượt gọi LLM, token và chi phí trong một phạm vi (một node LangGraph hoặc một lượt hỏi đáp).

`observability.traced()` mở một phạm vi quanh mỗi node; `llm.invoke_structured()` ghi vào phạm vi đang mở. Nhờ vậy
mọi event của node có gọi LLM mang `llm_calls`, `input_tokens`, `output_tokens`, `model`, `prompt_version`,
`usage_estimated`, `cost_usd` (khi biết giá) mà không phải truyền số liệu qua từng hàm.
Chỉ ghi số đếm và tên model — không ghi nội dung prompt/câu trả lời.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from functools import lru_cache, wraps
from typing import Any, TypeVar


@dataclass
class LLMUsage:
    calls: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float | None = 0.0  # None = có ít nhất một lượt gọi model chưa biết giá
    estimated: bool = False  # True = ít nhất một lượt provider không trả usage, token ước lượng theo ký tự
    model: str | None = None
    pii_redacted: int = 0  # số chỗ PII đã che trong message gửi LLM (chỉ đếm, không ghi nội dung)
    # C-7: lời gọi lỗi gần nhất — mã HTTP và tên lớp exception (không ghi thông báo lỗi, có thể chứa nội dung)
    error_status: int | None = None
    error_class: str | None = None

    def record(self, model: str, input_tokens: int, output_tokens: int, estimated: bool, cost: float | None) -> None:
        self.calls += 1
        self.input_tokens += input_tokens
        self.output_tokens += output_tokens
        self.estimated |= estimated
        self.model = model if self.model in (None, model) else "mixed"
        self.cost_usd = None if cost is None or self.cost_usd is None else self.cost_usd + cost

    def attrs(self) -> dict[str, str | int | float | bool]:
        errors: dict[str, str | int | float | bool] = {}
        if self.error_status is not None:
            errors["llm_error_status"] = self.error_status
        if self.error_class:
            errors["llm_error_class"] = self.error_class
        if not self.calls:
            return errors
        out: dict[str, str | int | float | bool] = {**errors,
            "llm_calls": self.calls,
            "input_tokens": self.input_tokens,
            "output_tokens": self.output_tokens,
            "model": self.model or "?",
            "prompt_version": _prompt_version(),
            "usage_estimated": self.estimated,
        }
        if self.cost_usd is not None:
            out["cost_usd"] = round(self.cost_usd, 6)
        if self.pii_redacted:
            out["pii_redacted"] = self.pii_redacted
        return out


_CURRENT: ContextVar[LLMUsage | None] = ContextVar("ai_core_llm_usage", default=None)


@contextmanager
def usage_scope() -> Iterator[LLMUsage]:
    usage = LLMUsage()
    token = _CURRENT.set(usage)
    try:
        yield usage
    finally:
        _CURRENT.reset(token)


def current_usage() -> LLMUsage | None:
    return _CURRENT.get()


@lru_cache(maxsize=1)
def _prompt_version() -> str:
    from ai_core.versions import prompt_version

    return prompt_version()


F = TypeVar("F", bound=Callable[..., Any])


def with_llm_usage(fn: F) -> F:
    """Cho hàm không chạy qua LangGraph (hỏi đáp Copilot, hỏi đáp kế hoạch): mở một phạm vi đếm, rồi thêm event
    `llm_usage` vào `trace_events` của kết quả nếu có lượt gọi LLM."""

    @wraps(fn)
    def wrapper(*args: Any, **kwargs: Any) -> Any:
        with usage_scope() as usage:
            result = fn(*args, **kwargs)
        attrs = usage.attrs()
        if not attrs or not hasattr(result, "trace_events"):
            return result
        events = list(result.trace_events)
        if not usage.calls:
            # Chỉ có lời gọi lỗi (C-7): gắn mã HTTP vào event đang mang `llm_error_type`, không thêm event mới.
            idx = next((i for i in range(len(events) - 1, -1, -1) if events[i].get("llm_error_type")), None)
            if idx is not None:
                events[idx] = {**events[idx], **attrs}
                return result.model_copy(update={"trace_events": events})
        return result.model_copy(update={"trace_events": [*events, {"node": "llm_usage", "status": "ok", **attrs}]})

    return wrapper  # type: ignore[return-value]
