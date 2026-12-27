"""Cấu hình chung cho test ai_core."""

import os

# Test không bao giờ gửi trace lên Langfuse thật (.env của dev có thể chứa key). Test tracing tự dựng client
# với exporter trong bộ nhớ (tests/test_tracing.py).
os.environ["LANGFUSE_ENABLED"] = "false"

import pytest  # noqa: E402


@pytest.fixture(autouse=True, scope="session")
def _no_real_langfuse():
    from ai_core import langfuse_tracing
    from ai_core.config import settings

    settings.langfuse_enabled = False
    langfuse_tracing.client.cache_clear()
    langfuse_tracing._callback_handler.cache_clear()
    yield
