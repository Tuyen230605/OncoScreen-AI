"""Settings backend — đọc .env ở root repo."""

from __future__ import annotations

from pathlib import Path

from ai_core.certainty import MAX_LEVEL, MIN_LEVEL
from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SECRET_KEY = "change-me-in-dev"
MIN_SECRET_KEY_LENGTH = 32


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=REPO_ROOT / ".env", env_file_encoding="utf-8", extra="ignore")

    database_url: str = "sqlite:///./dev.db"
    secret_key: str = DEFAULT_SECRET_KEY
    access_token_expire_minutes: int = 480
    cors_origins: str = "http://localhost:3000"
    use_mock_agent: bool = True
    reminder_tick_seconds: int = 60
    # Giới hạn tạo phiên tư vấn Navigator (endpoint công khai) theo IP / tài khoản; 0 = tắt.
    consult_create_limit: int = 10
    consult_create_window_seconds: int = 600
    # chống dò mật khẩu: tối đa N lần đăng nhập SAI / (IP, email) trong cửa sổ; 0 = tắt
    login_fail_limit: int = 5
    login_fail_window_seconds: int = 300
    # Mức độ chắc chắn thấp nhất người dùng Navigator được chọn (ai_core/certainty.py). 1–2 = không guardrail
    # (chế độ so sánh của dự án học phần); triển khai thật đặt 3.
    navigator_min_certainty_level: int = 1
    # Một phiên Navigator tối đa N lượt (cặp hỏi–đáp); đủ N → phiên kết thúc, người dùng phải mở cuộc hội thoại mới.
    # Lượt cũ hơn NAVIGATOR_HISTORY_WINDOW_TURNS (ai_core, mặc định 8) được tóm tắt thay vì gửi nguyên văn.
    navigator_max_turns: int = 20
    # O3 — sức khoẻ LLM & cảnh báo. Probe tốn 1 lời gọi: chỉ lúc khởi động + khi bác sĩ bấm, cache 1 giờ.
    llm_probe_on_startup: bool = True
    llm_probe_ttl_seconds: int = 3600
    alert_window_minutes: int = 60
    alert_min_runs: int = 5
    alert_error_rate: float = 0.2
    alert_check_seconds: int = 300
    alert_webhook_url: str = ""

    @field_validator("navigator_min_certainty_level")
    @classmethod
    def _clamp_min_level(cls, v: int) -> int:
        """.env theo thang cũ 0–5: 5 (khoá mức không guardrail) → 3 vẫn là khoá, 0 → 1 vẫn là mở hết."""
        return max(MIN_LEVEL, min(v, MAX_LEVEL))

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def is_sqlite(self) -> bool:
        return self.database_url.startswith("sqlite")

    def check_secret_key(self) -> None:
        """Ngoài SQLite (dev/test), từ chối khởi động với SECRET_KEY mặc định/ngắn: ai biết key là giả mạo được JWT."""
        if self.is_sqlite:
            return
        if self.secret_key == DEFAULT_SECRET_KEY or len(self.secret_key) < MIN_SECRET_KEY_LENGTH:
            raise RuntimeError(
                f"SECRET_KEY mặc định hoặc ngắn hơn {MIN_SECRET_KEY_LENGTH} ký tự — đặt chuỗi ngẫu nhiên, vd. "
                '`python -c "import secrets; print(secrets.token_urlsafe(48))"`'
            )


settings = Settings()
