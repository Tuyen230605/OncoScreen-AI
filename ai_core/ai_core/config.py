"""Cấu hình AI Core — đọc từ .env ở root repo (hoặc env hệ thống)."""

from __future__ import annotations

from pathlib import Path

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

PACKAGE_DIR = Path(__file__).resolve().parent
AI_CORE_DIR = PACKAGE_DIR.parent
REPO_ROOT = AI_CORE_DIR.parent
DATA_DIR = AI_CORE_DIR / "data"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=REPO_ROOT / ".env", env_file_encoding="utf-8", extra="ignore")

    llm_provider: str = "openrouter"  # openrouter | google | openai | anthropic | ollama
    llm_model: str = "openai/gpt-5.4-mini"
    llm_api_key: str | None = None
    google_api_key: str | None = None

    embedding_provider: str = "local"  # local | openai
    embedding_model: str = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
    embedding_api_key: str | None = None
    vector_store_dir: Path = DATA_DIR / "vector_store"
    rag_top_k: int = 6
    # Context window của Navigator: giữ nguyên văn N lượt (cặp hỏi–đáp) gần nhất; lượt cũ hơn → bản tóm tắt
    # (ai_core/conversation.py). Backend chặn phiên ở NAVIGATOR_MAX_TURNS (backend/app/config.py).
    navigator_history_window_turns: int = 8

    use_mock_agent: bool = True

    # Langfuse (tuỳ chọn): có đủ 2 key → xuất trace; xem ai_core/langfuse_tracing.py và docs/09_TRACING_LANGFUSE.md
    langfuse_enabled: bool = True
    langfuse_public_key: str | None = None
    langfuse_secret_key: str | None = None
    langfuse_base_url: str = "https://cloud.langfuse.com"
    langfuse_environment: str = "development"
    # Gửi nguyên văn prompt/câu trả lời lên Langfuse. CHỈ bật với dữ liệu giả lập hoặc Langfuse tự host (S5).
    langfuse_capture_content: bool = False

    @field_validator("vector_store_dir")
    @classmethod
    def resolve_vector_store_dir(cls, value: Path) -> Path:
        return value if value.is_absolute() else (REPO_ROOT / value).resolve()


settings = Settings()
