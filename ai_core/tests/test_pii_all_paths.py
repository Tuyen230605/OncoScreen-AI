"""PII phải bị che ở MỌI lời gọi LLM của Navigator: mức độ chắc chắn 0–5 và bước tóm tắt lượt cũ (không chỉ mức 5)."""

from __future__ import annotations

import re
from pathlib import Path
from types import SimpleNamespace

import pytest

import ai_core
from ai_core import certainty, conversation
from ai_core.agents.navigator import NavigatorAgent
from ai_core.schemas import ChatTurn, IntakeProfile

PHONE = "0912345678"
EMAIL = "lan.nguyen@example.com"


class _Recorder:
    def __init__(self) -> None:
        self.prompts: list[str] = []

    def invoke(self, messages):
        self.prompts.append("\n".join(str(m.content) for m in messages))
        return SimpleNamespace(content="- Người dùng đã hỏi về tầm soát.")

    def with_structured_output(self, schema):
        outer = self

        class _Bound:
            def invoke(self, messages):
                outer.prompts.append("\n".join(str(m.content) for m in messages))
                if schema.__name__ == "_ExtractedIntake":
                    return {}
                return {"reply": "Bạn nên tìm hiểu thêm.", "source_ids": [], "insufficient_evidence": False}

        return _Bound()


@pytest.mark.parametrize("level", [1, 2, 3])
def test_no_llm_call_receives_pii(monkeypatch, level):
    conversation.clear_cache()
    llm = _Recorder()
    monkeypatch.setattr("ai_core.llm.get_chat_model", lambda: llm)
    history = [ChatTurn(role="user", content=f"Email của tôi là {EMAIL}"), ChatTurn(role="assistant", content="Vâng.")]
    for i in range(9):  # đẩy lượt có email ra khỏi cửa sổ 8 lượt → đi qua bước tóm tắt
        history += [ChatTurn(role="user", content=f"Câu hỏi {i}"), ChatTurn(role="assistant", content=f"Trả lời {i}")]
    with certainty.use_level(level):
        NavigatorAgent(use_llm=True, dense=False).run(
            message=f"Số tôi là {PHONE}, chụp nhũ ảnh bao lâu một lần?",
            answers=[], intake=IntakeProfile(age=45, gender="female"), history=history,
        )
    conversation.clear_cache()
    sent = "\n".join(llm.prompts)
    assert any("tóm tắt các lượt cũ" in p for p in llm.prompts) and "Câu hỏi 8" in sent
    assert PHONE not in sent and EMAIL not in sent


def test_llm_is_only_called_through_the_redacting_gateway():
    """Gọi thẳng `get_chat_model()` bỏ qua che PII, hạn chót và đếm chi phí → chỉ llm.py và smoke test được phép."""
    root = Path(ai_core.__file__).parent
    direct = {
        str(p.relative_to(root)).replace("\\", "/")
        for p in root.rglob("*.py")
        if re.search(r"get_chat_model\(", p.read_text(encoding="utf-8"))
    }
    assert direct <= {"llm.py", "llm_smoke.py"}
