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

    @field_validator("vector_store_dir")
    @classmethod
    def resolve_vector_store_dir(cls, value: Path) -> Path:
        return value if value.is_absolute() else (REPO_ROOT / value).resolve()


settings = Settings()
