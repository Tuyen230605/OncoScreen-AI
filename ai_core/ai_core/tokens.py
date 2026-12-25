"""Đếm token cho context window — hai con số khác nhau, cả hai đều lên Langfuse:

1. **Ước lượng trước khi gọi** (`count`, `breakdown`): tiktoken `o200k_base`. Gemma/Gemini dùng tokenizer khác nên
   đây là ước lượng (lệch vài chục %), nhưng đủ để biết phần nào của prompt chiếm chỗ (tài liệu, lịch sử, tóm tắt…).
   Không có tiktoken/không tải được bảng mã → ~3 ký tự/token (tiếng Việt có dấu).
2. **Token thật do nhà cung cấp trả về** (`UsageCallback` + `meter`): cộng dồn mọi lời gọi LLM trong một lượt
   (trích xuất intake, tóm tắt hội thoại, trả lời) → score `tokens_input/output/total`, `llm_calls` trên trace.
"""

from __future__ import annotations

import logging
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from functools import lru_cache
from typing import Any

from langchain_core.callbacks import BaseCallbackHandler

logger = logging.getLogger(__name__)

CHARS_PER_TOKEN_FALLBACK = 3.0


@lru_cache(maxsize=1)
def _encoding() -> Any | None:
    try:
        import tiktoken

        return tiktoken.get_encoding("o200k_base")
    except Exception:  # noqa: BLE001 — thiếu package/không tải được bảng mã → dùng ước lượng theo ký tự
        logger.warning("tiktoken_unavailable: token count falls back to chars/%s", CHARS_PER_TOKEN_FALLBACK)
        return None


def count(text: str | None) -> int:
    """Số token ước lượng của một đoạn văn bản."""
    if not text:
        return 0
    enc = _encoding()
    if enc is None:
        return max(1, round(len(text) / CHARS_PER_TOKEN_FALLBACK))
    return len(enc.encode(text, disallowed_special=()))


def breakdown(sections: dict[str, str]) -> dict[str, int]:
    """Token theo từng phần của prompt: {"tok_<phần>": n, …, "tok_prompt_est": tổng} — thuộc tính phẳng cho trace."""
    out = {f"tok_{name}": count(text) for name, text in sections.items()}
    out["tok_prompt_est"] = sum(out.values())
    return out


@dataclass
class UsageMeter:
    """Token thật của mọi lời gọi LLM trong một lượt chạy agent."""

    input: int = 0
    output: int = 0
    total: int = 0
    calls: int = 0

    def add(self, input_tokens: int, output_tokens: int, total_tokens: int | None = None) -> None:
        self.input += input_tokens
        self.output += output_tokens
        self.total += total_tokens if total_tokens is not None else input_tokens + output_tokens
        self.calls += 1

    def scores(self) -> dict[str, float]:
        return {
            "tokens_input": self.input,
            "tokens_output": self.output,
            "tokens_total": self.total,
            "llm_calls": self.calls,
        }


_METER: ContextVar[UsageMeter | None] = ContextVar("ai_core_usage_meter", default=None)


@contextmanager
def meter() -> Iterator[UsageMeter]:
    """Đo token thật trong khối lệnh. Node LangGraph chạy ở thread khác vẫn thấy cùng đối tượng (context được
    sao chép sang thread)."""
    m = UsageMeter()
    token = _METER.set(m)
    try:
        yield m
    finally:
        _METER.reset(token)


def _usage_from(response: Any) -> tuple[int, int, int | None] | None:
    """Usage của một LLMResult: ưu tiên `usage_metadata` (chuẩn LangChain), rồi `llm_output.token_usage` (OpenAI)."""
    for gens in getattr(response, "generations", None) or []:
        for gen in gens:
            usage = getattr(getattr(gen, "message", None), "usage_metadata", None)
            if usage:
                return int(usage.get("input_tokens", 0)), int(usage.get("output_tokens", 0)), usage.get("total_tokens")
    raw = (getattr(response, "llm_output", None) or {}).get("token_usage") or {}
    if raw:
        return int(raw.get("prompt_tokens", 0)), int(raw.get("completion_tokens", 0)), raw.get("total_tokens")
    return None


class UsageCallback(BaseCallbackHandler):
    """Gắn vào chat model: mỗi lời gọi LLM xong → cộng token thật vào meter của lượt đang chạy (nếu có)."""

    run_inline = True  # chạy ngay trong thread gọi LLM → thấy ContextVar của lượt chạy

    def on_llm_end(self, response: Any, **_: Any) -> None:
        m = _METER.get()
        usage = _usage_from(response)
        if m is not None and usage is not None:
            m.add(*usage)


USAGE_CALLBACK = UsageCallback()
