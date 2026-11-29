"""Factory tạo chat model theo LLM_PROVIDER. Node chỉ gọi `get_chat_model()`, không import provider trực tiếp.

Mọi client đặt timeout và số lần thử lại tường minh: provider treo/chậm → exception → agent rơi về câu trả lời xác định
(fail-safe), không giữ request của backend vô thời hạn.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from functools import lru_cache

from langchain_core.language_models import BaseChatModel

from ai_core.config import settings

LLM_TIMEOUT_SECONDS = 20.0
LLM_MAX_RETRIES = 1
GOOGLE_OPENAI_BASE_URL = "https://generativelanguage.googleapis.com/v1beta/openai/"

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
        if _has_real_key(settings.llm_api_key) and default_provider == "openrouter":
            for m, label in _CURATED_OPENROUTER:
                _add("openrouter", m, label)
            if f"openrouter:{default_model}" not in seen:
                _add("openrouter", default_model, f"{default_model} (OpenRouter)")
        elif _has_real_key(settings.llm_api_key) and default_provider in {"openai", "anthropic"}:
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


@lru_cache(maxsize=16)
def _build_chat_model(provider: str, model: str) -> BaseChatModel:
    if provider == "anthropic":
        from langchain_anthropic import ChatAnthropic

        return ChatAnthropic(
            model=model,
            api_key=settings.llm_api_key,
            max_tokens=4096,
            timeout=LLM_TIMEOUT_SECONDS,
            max_retries=LLM_MAX_RETRIES,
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
            timeout=LLM_TIMEOUT_SECONDS,
            max_retries=LLM_MAX_RETRIES,
            **options,
        )
    if provider == "ollama":
        from langchain_ollama import ChatOllama  # pip install -e ".[ollama]"

        # ChatOllama không có max_retries; timeout đặt trên httpx client bên dưới.
        return ChatOllama(model=model, temperature=0, client_kwargs={"timeout": LLM_TIMEOUT_SECONDS})
    raise ValueError(f"Unknown LLM_PROVIDER={provider!r}")


def get_chat_model() -> BaseChatModel:
    override = _MODEL_OVERRIDE.get()
    if override is not None:
        return _build_chat_model(override[0], override[1])
    return _build_chat_model(settings.llm_provider.lower(), settings.llm_model)


# Giữ tương thích với test/script gọi `get_chat_model.cache_clear()`
get_chat_model.cache_clear = _build_chat_model.cache_clear  # type: ignore[attr-defined]
