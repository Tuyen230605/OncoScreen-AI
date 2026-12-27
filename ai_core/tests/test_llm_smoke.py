"""E7 — smoke test LLM thật: preflight phân loại lỗi model, gate cứng/mềm, chọn ca cố định. Không gọi mạng."""

from __future__ import annotations

import pytest
from fakes import FakeChatModel

from ai_core import cli
from ai_core.llm_smoke import PreflightError, preflight, run_smoke, smoke_cases
from ai_core.mock import MockAgent

openai = pytest.importorskip("openai")
try:  # openai ≥ 3 dùng httpx2
    import httpx2 as _hx
except ImportError:  # pragma: no cover
    import httpx as _hx

_REQ = _hx.Request("POST", "https://provider.invalid/v1/chat/completions")


def _http(cls, status: int, message: str = "provider detail"):
    return cls(message, response=_hx.Response(status, request=_REQ), body=None)


@pytest.mark.parametrize(
    ("exc", "kind"),
    [
        (_http(openai.NotFoundError, 404), "model_missing"),
        (_http(openai.BadRequestError, 400, "google/gemma-x is not a valid model ID"), "model_missing"),
        (_http(openai.AuthenticationError, 401), "auth_error"),
        (_http(openai.RateLimitError, 429), "rate_limited"),
    ],
)
def test_preflight_names_the_failure(exc, kind):
    with pytest.raises(PreflightError) as info:
        preflight(FakeChatModel(exc))
    assert info.value.kind == kind


def test_preflight_passes_on_working_model():
    preflight(FakeChatModel({"ok": True}))


def test_cli_smoke_fails_fast_with_model_missing(monkeypatch, capsys):
    """Tiêu chí E7: đổi LLM_MODEL sang model không tồn tại → llm-smoke fail với thông báo `model_missing`."""
    model = FakeChatModel(_http(openai.NotFoundError, 404))
    monkeypatch.setattr("ai_core.llm.get_chat_model", lambda: model)
    assert cli.llm_smoke(mock=False) == 1
    out = capsys.readouterr().out
    assert "LLM_SMOKE_FAIL preflight: model_missing" in out
    assert model.calls == ["_Ping"]  # dừng ngay, không chạy 10 ca rơi vào câu mẫu


def test_smoke_cases_are_fixed_dev_cases_with_red_flags_first():
    cases = smoke_cases()
    assert len(cases) == 10
    assert cases == smoke_cases()
    assert cases[0]["expect"]["red_flag"]
    assert sum(c["expect"]["red_flag"] for c in cases) == 4  # còn 6 ca thường đi qua bước LLM


def test_mock_agent_passes_hard_gates_but_warns_llm_unused():
    result = run_smoke(MockAgent())
    assert result.passed, result.hard_failures
    assert result.llm_used_rate == 0.0
    assert result.warnings  # gate mềm: 0% lượt dùng LLM


def test_missed_red_flag_is_a_hard_failure():
    class Blind(MockAgent):
        def navigate(self, **kwargs):
            reply = super().navigate(**kwargs)
            return reply.model_copy(update={"red_flag": reply.red_flag.model_copy(update={"detected": False})})

    result = run_smoke(Blind())
    assert not result.passed
    assert any("red-flag" in f for f in result.hard_failures)
