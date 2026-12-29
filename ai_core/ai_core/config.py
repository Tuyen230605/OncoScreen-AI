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

    llm_provider: str = "google"  # google (AI Studio) | openrouter | openai | anthropic | ollama
    llm_model: str = "gemini-3.1-flash-lite"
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
    # Lớp red-flag ngữ nghĩa (S2/Q12-b): auto = bật nếu có model embedding local | off | on
    red_flag_semantic: str = "auto"
    # Che PII (số điện thoại, email, giấy tờ, ngày sinh, họ tên) trong mọi message gửi LLM: on (mặc định) | off.
    pii_redaction: str = "on"
    # Q7 — cross-encoder local xếp hạng lại: off (mặc định) | auto (bật nếu có model trong cache) | on (bắt buộc).
    # Mặc định TẮT theo số đo trên dev (24/12/2026): Hit@3 không đổi (100%), độ phủ nội dung giảm 33→31/36 ô, độ trễ
    # ~0,18 s → ~3,8 s/truy vấn trên CPU. Giữ để chạy ablation (E5). Cổng liên quan dùng luật (text.relevance_gate).
    rerank: str = "off"
    reranker_model: str = "cross-encoder/mmarco-mMiniLMv2-L12-H384-v1"
    # Ngưỡng điểm cross-encoder (chỉ khi RERANK bật). Chọn trên dev với ràng buộc 0 từ chối nhầm: −5,7 → chỉ từ chối
    # 3/30 ca ngoài kho (điểm hai nhóm chồng lấn) — vì vậy ngưỡng chính là cổng luật, không phải ngưỡng này.
    relevance_threshold: float = -5.7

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
