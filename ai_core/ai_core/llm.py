"""Factory tạo chat model theo LLM_PROVIDER. Node chỉ gọi `get_chat_model()`, không import provider trực tiếp.

Mọi client đặt timeout và số lần thử lại tường minh: provider treo/chậm → exception → agent rơi về câu trả lời xác định
(fail-safe), không giữ request của backend vô thời hạn.

Huỷ lời gọi khi hết hạn: lời gọi có hạn chót dùng một client có timeout HTTP = thời gian còn lại của lượt (làm tròn
lên giây) và KHÔNG tự thử lại trong SDK. Hết hạn → chính HTTP client đóng kết nối, request không chạy nốt ở nền tới
timeout mặc định (trước đây tới 20 s × 2 lần thử sau khi người dùng đã nhận câu mẫu, vẫn tốn quota provider).
`invoke_structured` tự thử lại MỘT lần khi provider lỗi nhanh (`provider_down`) và còn đủ thời gian; không thử lại
khi bị rate-limit (tốn quota vô ích) hay timeout (đã hết thời gian).
"""

from __future__ import annotations

import contextvars
import json
import math
import time
from collections.abc import Iterator, Sequence
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FuturesTimeout
from contextlib import contextmanager
from contextvars import ContextVar
from functools import lru_cache
from typing import Any, Literal

from langchain_core.language_models import BaseChatModel
from pydantic import ValidationError

from ai_core.config import settings

LLM_TIMEOUT_SECONDS = 20.0
LLM_MAX_RETRIES = 1
GOOGLE_OPENAI_BASE_URL = "https://generativelanguage.googleapis.com/v1beta/openai/"
# R1: tổng thời gian cho MỌI lời gọi LLM của một lượt (Navigator có thể gọi 2 lần nối tiếp; mỗi lần tối đa
# LLM_TIMEOUT_SECONDS × (1 + LLM_MAX_RETRIES)). Hết ngân sách → bỏ LLM, trả câu trả lời mẫu.
LLM_TURN_BUDGET_SECONDS = 30.0
MIN_CALL_SECONDS = 1.0  # còn ít hơn mức này thì không bắt đầu lời gọi mới
RETRY_MIN_SECONDS = 2.0  # thử lại sau lỗi provider_down chỉ khi còn ≥ MIN_CALL_SECONDS + mức này
GRAPH_RECURSION_LIMIT = 12  # đồ thị hiện tuyến tính ≤ 6 node; vượt mức này = vòng lặp ngoài ý muốn

LLMErrorType = Literal[
    "deadline", "timeout", "rate_limited", "model_missing", "auth_error", "provider_down", "schema_error", "unknown"
]
LLM_ERROR_TYPES: tuple[str, ...] = LLMErrorType.__args__  # type: ignore[attr-defined]


class LLMDeadlineExceeded(TimeoutError):
    """Hết ngân sách thời gian của lượt (không phải timeout của provider)."""


def _status_code(exc: BaseException) -> int | None:
    status = getattr(exc, "status_code", None)
    if status is None:
        status = getattr(getattr(exc, "response", None), "status_code", None)
    return status if isinstance(status, int) else None


def classify_llm_error(exc: BaseException) -> LLMErrorType:
    """Ánh xạ exception của provider (openai/anthropic/httpx/langchain) về một nhãn cố định để đếm và cảnh báo.

    Dựa vào lớp exception và mã HTTP. Chỉ đọc thông báo lỗi ở một chỗ: HTTP 400 nhắc tới "model"
    (OpenRouter/Google trả 400 khi model bị gỡ hoặc sai tên). Nhãn trả về không chứa nội dung lỗi.
    """
    if isinstance(exc, LLMDeadlineExceeded):
        return "deadline"
    names = {cls.__name__ for cls in type(exc).__mro__}
    status = _status_code(exc)
    if isinstance(exc, TimeoutError) or any("Timeout" in n for n in names):
        return "timeout"
    if status == 429 or "RateLimitError" in names:
        return "rate_limited"
    if status in {404, 410} or "NotFoundError" in names:
        return "model_missing"
    if status == 400 and "model" in str(exc).lower():
        return "model_missing"
    if status in {401, 403} or names & {"AuthenticationError", "PermissionDeniedError"}:
        return "auth_error"
    if (status is not None and status >= 500) or isinstance(exc, ConnectionError) or any(
        "Connection" in n or "InternalServer" in n or "ServiceUnavailable" in n for n in names
    ):
        return "provider_down"
    if isinstance(exc, ValidationError | json.JSONDecodeError) or "OutputParserException" in names:
        return "schema_error"
    return "unknown"


def turn_deadline(budget: float | None = None) -> float:
    """Mốc `time.monotonic()` mà sau đó lượt hiện tại không được gọi LLM nữa."""
    return time.monotonic() + (LLM_TURN_BUDGET_SECONDS if budget is None else budget)


_EXECUTOR = ThreadPoolExecutor(max_workers=8, thread_name_prefix="llm-call")


def invoke_with_deadline(runnable: Any, messages: Sequence[Any], deadline: float | None) -> Any:
    """Gọi `runnable.invoke(messages)` nhưng trả quyền điều khiển khi hết `deadline`.

    Lời gọi đã quá hạn vẫn chạy nốt trong luồng nền tới timeout của provider (không huỷ được I/O đồng bộ),
    nhưng kết quả bị bỏ — request của người dùng không phải chờ.
    """
    if deadline is None:
        return runnable.invoke(messages)
    remaining = deadline - time.monotonic()
    if remaining < MIN_CALL_SECONDS:
        raise LLMDeadlineExceeded("turn budget exhausted before call")
    future = _EXECUTOR.submit(contextvars.copy_context().run, runnable.invoke, messages)
    try:
        return future.result(timeout=remaining)
    except FuturesTimeout:
        # Từ Python 3.11 FuturesTimeout chính là TimeoutError: lời gọi đã xong mà tự ném TimeoutError (timeout của
        # provider) thì giữ nguyên exception đó, không gán nhầm thành hết ngân sách lượt.
        if future.done() and not future.cancelled():
            raise
        future.cancel()
        raise LLMDeadlineExceeded("turn budget exhausted during call") from None

# Cho phép ghi đè (provider, model) an toàn theo từng request (thread/async-safe) khi so sánh model.
_MODEL_OVERRIDE: ContextVar[tuple[str, str] | None] = ContextVar("ai_core_model_override", default=None)

# Danh sách model cho phép chọn thử nghiệm (allowlist — không cho client truyền model tuỳ ý).
_CURATED_OPENROUTER: tuple[tuple[str, str], ...] = (
    ("google/gemma-4-31b-it", "Gemma 4 31B IT (OpenRouter)"),
    ("google/gemma-3-4b-it", "Gemma 3 4B IT (OpenRouter)"),
    ("google/gemma-4-26b-a4b-it", "Gemma 4 26B MoE (OpenRouter)"),
    ("google/gemma-3-12b-it", "Gemma 3 12B IT (OpenRouter)"),
)
_CURATED_GOOGLE: tuple[tuple[str, str], ...] = (
    ("gemini-3.1-flash-lite", "Gemini 3.1 Flash-Lite (Google AI Studio)"),
)


def _has_real_key(key: str | None) -> bool:
    if not key:
        return False
    stripped = key.strip()
    return bool(stripped) and not stripped.endswith("...")


@contextmanager
def use_model_override(provider: str | None, model: str | None) -> Iterator[None]:
    """Tạm thời chọn (provider, model) trong phạm vi lời gọi hiện tại."""
    if not provider or not model:
        yield
        return
    token = _MODEL_OVERRIDE.set((provider.lower(), model))
    try:
        yield
    finally:
        _MODEL_OVERRIDE.reset(token)


def available_models(*, force_mock: bool = False) -> tuple[str, list[dict[str, str]]]:
    """Trả về `(default_id, danh sách model khả dụng)` theo API key đang cấu hình ở server."""
    items: list[dict[str, str]] = []
    seen: set[str] = set()

    def _add(provider: str, model: str, label: str) -> None:
        mid = f"{provider}:{model}"
        if mid in seen:
            return
        seen.add(mid)
        items.append({"id": mid, "provider": provider, "model": model, "label": label})

    default_provider = settings.llm_provider.lower()
    default_model = settings.llm_model
    default_id = "mock:mock" if force_mock else f"{default_provider}:{default_model}"

    if not force_mock:
        # Key OpenRouter ("sk-or-…") vẫn cho chọn model OpenRouter khi mặc định là nhà cung cấp khác.
        openrouter_key = default_provider == "openrouter" or (settings.llm_api_key or "").startswith("sk-or-")
        if _has_real_key(settings.llm_api_key) and openrouter_key:
            for m, label in _CURATED_OPENROUTER:
                _add("openrouter", m, label)
            if default_provider == "openrouter" and f"openrouter:{default_model}" not in seen:
                _add("openrouter", default_model, f"{default_model} (OpenRouter)")
        if _has_real_key(settings.llm_api_key) and default_provider in {"openai", "anthropic"}:
            _add(default_provider, default_model, f"{default_model} ({default_provider})")
        elif default_provider == "ollama":
            _add("ollama", default_model, f"{default_model} (Ollama local)")

        google_key = settings.google_api_key or (settings.llm_api_key if default_provider == "google" else None)
        if _has_real_key(google_key):
            for m, label in _CURATED_GOOGLE:
                _add("google", m, label)
            if default_provider == "google" and f"google:{default_model}" not in seen:
                _add("google", default_model, f"{default_model} (Google AI Studio)")

    _add("mock", "mock", "MockAgent (Không gọi LLM — chỉ luật & RAG)")
    if default_id not in seen:
        default_id = items[0]["id"]
    return default_id, items


@lru_cache(maxsize=64)
def _build_chat_model(
    provider: str, model: str, timeout: float = LLM_TIMEOUT_SECONDS, max_retries: int = LLM_MAX_RETRIES
) -> BaseChatModel:
    from ai_core.langfuse_tracing import langchain_callbacks
    from ai_core.tokens import USAGE_CALLBACK

    # Callback Langfuse gắn một lần lúc tạo model: mọi lời gọi LLM thành `generation` lồng dưới node đang chạy
    # (prompt, output, token, độ trễ). Rỗng khi chưa cấu hình Langfuse.
    # UsageCallback luôn gắn: cộng token thật của từng lời gọi vào lượt đang chạy (ai_core/tokens.py).
    callbacks = [USAGE_CALLBACK, *langchain_callbacks()]
    if provider == "anthropic":
        from langchain_anthropic import ChatAnthropic

        return ChatAnthropic(
            model=model,
            api_key=settings.llm_api_key,
            max_tokens=4096,
            timeout=timeout,
            max_retries=max_retries,
            callbacks=callbacks,
        )
    if provider in {"openai", "openrouter", "google"}:
        from langchain_openai import ChatOpenAI  # pip install -e ".[openai]"

        api_key = settings.llm_api_key
        options: dict[str, str] = {}
        if provider == "openrouter":
            options["base_url"] = "https://openrouter.ai/api/v1"
        elif provider == "google":
            options["base_url"] = GOOGLE_OPENAI_BASE_URL
            api_key = settings.google_api_key or settings.llm_api_key
        return ChatOpenAI(
            model=model,
            api_key=api_key,
            temperature=0,
            timeout=timeout,
            max_retries=max_retries,
            callbacks=callbacks,
            **options,
        )
    if provider == "ollama":
        from langchain_ollama import ChatOllama  # pip install -e ".[ollama]"

        # ChatOllama không có max_retries; timeout đặt trên httpx client bên dưới.
        return ChatOllama(model=model, temperature=0, client_kwargs={"timeout": timeout}, callbacks=callbacks)
    raise ValueError(f"Unknown LLM_PROVIDER={provider!r}")


def current_model_id() -> str:
    """`provider:model` dùng cho lời gọi hiện tại (tính cả ghi đè theo request)."""
    provider, model = _MODEL_OVERRIDE.get() or (settings.llm_provider.lower(), settings.llm_model)
    return f"{provider}:{model}"


def health_check() -> dict[str, str | float | bool]:
    """Gọi thử model hiện tại bằng một prompt rất ngắn, không chứa dữ liệu người dùng.

    Sự cố thực tế (29/11/2026): model `:free` bị gỡ khỏi OpenRouter → mọi lượt rơi về câu mẫu mà không ai biết.
    Chạy `python -m ai_core.cli health` trước khi demo/eval.
    """
    from time import monotonic

    from langchain_core.messages import HumanMessage

    start = monotonic()
    result: dict[str, str | float | bool] = {"model": current_model_id()}
    try:
        reply = get_chat_model().invoke([HumanMessage(content="Trả lời đúng một từ: OK")])
        result["ok"] = bool(str(getattr(reply, "content", "")).strip())
    except Exception as exc:  # noqa: BLE001 — báo lỗi dạng dữ liệu
        result.update(ok=False, error_type=type(exc).__name__, error=str(exc)[:200])
    result["latency_ms"] = round((monotonic() - start) * 1000, 1)
    return result


def get_chat_model() -> BaseChatModel:
    override = _MODEL_OVERRIDE.get()
    if override is not None:
        return _build_chat_model(override[0], override[1])
    return _build_chat_model(settings.llm_provider.lower(), settings.llm_model)


def for_remaining_time(model: Any, remaining: float) -> Any:
    """Client cùng (provider, model) nhưng timeout HTTP = `remaining` (làm tròn lên giây, ≤ LLM_TIMEOUT_SECONDS) và
    không thử lại trong SDK. Model giả (test) hoặc model không phải client mặc định → trả nguyên."""
    provider, name = current_model()
    try:
        default = _build_chat_model(provider, name)
    except Exception:  # noqa: BLE001 — thiếu gói provider: để lời gọi gốc tự báo lỗi
        return model
    if model is not default:
        return model
    seconds = float(min(LLM_TIMEOUT_SECONDS, max(1, math.ceil(remaining))))
    return _build_chat_model(provider, name, seconds, 0)


# Giữ tương thích với test/script gọi `get_chat_model.cache_clear()`
get_chat_model.cache_clear = _build_chat_model.cache_clear  # type: ignore[attr-defined]


def current_model() -> tuple[str, str]:
    """(provider, model) đang dùng cho lời gọi hiện tại (tính cả ghi đè theo request)."""
    override = _MODEL_OVERRIDE.get()
    return override if override is not None else (settings.llm_provider.lower(), settings.llm_model)


def _usage_from_raw(raw: Any) -> tuple[int, int] | None:
    meta = getattr(raw, "usage_metadata", None) or {}
    if "input_tokens" in meta and "output_tokens" in meta:
        return int(meta["input_tokens"]), int(meta["output_tokens"])
    return None


def _estimate_tokens(text: str) -> int:
    return max(1, len(text) // 3)


def _bind(schema: type | None, deadline: float | None) -> tuple[Any, bool]:
    model = get_chat_model()
    if deadline is not None:
        model = for_remaining_time(model, deadline - time.monotonic())
    if schema is None:
        return model, False
    try:
        return model.with_structured_output(schema, include_raw=True), True
    except TypeError:  # model giả trong test không nhận include_raw
        return model.with_structured_output(schema), False


_requests_sent = 0


def requests_sent() -> int:
    """Số request đã gửi tới provider trong tiến trình (kể cả lần tự thử lại) — để giữ trần request/ngày (A-3)."""
    return _requests_sent


def _invoke_once_or_retry(schema: type | None, messages: Sequence[Any], deadline: float | None) -> tuple[Any, bool]:
    global _requests_sent
    bound, with_raw = _bind(schema, deadline)
    _requests_sent += 1
    try:
        return invoke_with_deadline(bound, messages, deadline), with_raw
    except Exception as exc:
        retryable = classify_llm_error(exc) == "provider_down"
        if deadline is None or not retryable or deadline - time.monotonic() < MIN_CALL_SECONDS + RETRY_MIN_SECONDS:
            raise
    bound, with_raw = _bind(schema, deadline)
    _requests_sent += 1
    return invoke_with_deadline(bound, messages, deadline), with_raw


def invoke_structured(schema: type, messages: Sequence[Any], deadline: float | None) -> Any:
    """O1: gọi model với structured output, ghi lượt gọi + token + chi phí vào `usage_scope` đang mở; trả kết quả parse.

    Dùng `include_raw=True` để lấy `usage_metadata`. Provider không trả usage (một số model free, Ollama) hoặc model
    giả trong test → token ước lượng theo ký tự, đánh dấu `usage_estimated`. Lỗi parse → ném lại để agent rơi về
    câu trả lời mẫu như trước (`classify_llm_error` → `schema_error`).
    """
    return _invoke(schema, messages, deadline)


def invoke_text(messages: Sequence[Any], deadline: float | None) -> str:
    """Như `invoke_structured` nhưng trả văn bản tự do (mức độ chắc chắn 1, tóm tắt hội thoại). Mọi lời gọi LLM có dữ
    liệu người dùng phải đi qua một trong hai hàm này để được che PII, giới hạn thời gian và đếm chi phí."""
    return str(getattr(_invoke(None, messages, deadline), "content", "") or "").strip()


def _invoke(schema: type | None, messages: Sequence[Any], deadline: float | None) -> Any:
    from ai_core.guardrails.pii import redact_messages
    from ai_core.observability import llm_timer
    from ai_core.pricing import cost_usd
    from ai_core.usage import current_usage

    redacted = 0
    if settings.pii_redaction.lower() != "off":
        messages, redacted = redact_messages(messages)
    usage = current_usage()
    try:
        with llm_timer():
            out, with_raw = _invoke_once_or_retry(schema, messages, deadline)
        raw = out if schema is None else None
        if with_raw and isinstance(out, dict) and "parsed" in out and "raw" in out:
            if out.get("parsing_error") is not None:
                raise out["parsing_error"]
            raw, out = out["raw"], out["parsed"]
    except Exception as exc:
        if usage is not None:  # C-7: để biết lỗi `unknown` là gì mà không ghi nội dung lỗi
            usage.error_status = _status_code(exc)
            usage.error_class = type(exc).__name__
        raise
    if usage is not None:
        provider, name = current_model()
        counted = _usage_from_raw(raw)
        if counted is None:
            prompt = "\n".join(str(getattr(m, "content", m)) for m in messages)
            if schema is None:
                result = str(getattr(out, "content", "") or "")
            else:
                result = out.model_dump_json() if hasattr(out, "model_dump_json") else json.dumps(out, default=str)
            counted, estimated = (_estimate_tokens(prompt), _estimate_tokens(result)), True
        else:
            estimated = False
        usage.record(f"{provider}:{name}", counted[0], counted[1], estimated, cost_usd(provider, name, *counted))
        usage.pii_redacted += redacted
    return out
