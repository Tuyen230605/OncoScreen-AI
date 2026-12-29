"""Danh sách model cho giao diện: mặc định Google AI Studio, vẫn giữ OpenRouter khi có key."""

import pytest

from ai_core.config import Settings, settings
from ai_core.llm import available_models


@pytest.fixture
def google_default(monkeypatch):
    monkeypatch.setattr(settings, "llm_provider", "google")
    monkeypatch.setattr(settings, "llm_model", "gemini-3.1-flash-lite")
    monkeypatch.setattr(settings, "google_api_key", "test-google-key")
    monkeypatch.setattr(settings, "llm_api_key", None)


def test_code_default_is_google_ai_studio():
    assert Settings.model_fields["llm_provider"].default == "google"
    assert Settings.model_fields["llm_model"].default == "gemini-3.1-flash-lite"


def test_google_is_default_and_openrouter_stays_selectable(google_default, monkeypatch):
    default_id, models = available_models()
    assert default_id == "google:gemini-3.1-flash-lite"
    assert {m["provider"] for m in models} == {"google", "mock"}

    monkeypatch.setattr(settings, "llm_api_key", "sk-or-test")
    default_id, models = available_models()
    assert default_id == "google:gemini-3.1-flash-lite"
    assert {m["provider"] for m in models} == {"google", "openrouter", "mock"}


def test_key_of_other_provider_is_not_offered_as_openrouter(google_default, monkeypatch):
    monkeypatch.setattr(settings, "llm_api_key", "sk-other-provider")
    assert "openrouter" not in {m["provider"] for m in available_models()[1]}
