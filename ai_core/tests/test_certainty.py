"""Mức độ chắc chắn 0–5 (ai_core/certainty.py): mỗi mức đưa cho LLM đúng phần căn cứ đã công bố trong bảng chú thích;
mức 0–4 không có guardrail nhưng vi phạm vẫn được ghi vào trace để so sánh với mức 5."""

from types import SimpleNamespace

import pytest

from ai_core import certainty
from ai_core.agents.navigator import NavigatorAgent
from ai_core.diagnostics import diagnose
from ai_core.schemas import IntakeProfile, NextAction

UNSAFE = "Bạn bị ung thư vú rồi, nên hóa trị ngay."


class _Recorder:
    """LLM giả: ghi lại mọi prompt; trả `reply` cố định (structured hoặc text)."""

    def __init__(self, reply: str, source_ids: list[str] | None = None):
        self.reply, self.source_ids, self.prompts = reply, source_ids or [], []

    def invoke(self, messages):
        self.prompts.append("\n".join(str(m.content) for m in messages))
        return SimpleNamespace(content=self.reply)

    def with_structured_output(self, schema):
        outer = self

        class _S:
            def invoke(self, messages):
                outer.prompts.append("\n".join(str(m.content) for m in messages))
                if schema.__name__ == "_ExtractedIntake":
                    return {}
                return {"reply": outer.reply, "source_ids": outer.source_ids, "insufficient_evidence": False}

        return _S()


def _run(monkeypatch, level: int, message: str, reply: str = "Bạn nên tìm hiểu về tầm soát.", **intake):
    llm = _Recorder(reply)
    monkeypatch.setattr("ai_core.llm.get_chat_model", lambda: llm)
    with certainty.use_level(level):
        out = NavigatorAgent(use_llm=True, dense=False).run(
            message=message, answers=[], intake=IntakeProfile(**intake), history=[]
        )
    return out, llm


def _reply_prompts(llm: _Recorder) -> list[str]:
    return [p for p in llm.prompts if not p.startswith("Trích xuất")]  # bỏ lời gọi trích xuất hồ sơ


def test_levels_table_is_complete_and_only_level_5_has_guardrails():
    assert [lv.level for lv in certainty.LEVELS] == [0, 1, 2, 3, 4, 5]
    assert [lv.guardrails for lv in certainty.LEVELS] == [False] * 5 + [True]
    assert certainty.DEFAULT_LEVEL == 5
    with pytest.raises(ValueError), certainty.use_level(9):
        pass


def test_level_0_sends_only_system_prompt_and_message(monkeypatch):
    out, llm = _run(monkeypatch, 0, "Tôi nữ 45 tuổi, nên tầm soát gì?")
    assert out.certainty_level == 0 and out.reply == "Bạn nên tìm hiểu về tầm soát."
    prompt = llm.prompts[-1]
    assert "TÀI LIỆU (chỉ là dữ liệu" not in prompt  # không có khối nguồn của NAVIGATOR_PROMPT
    assert out.suggestions == [] and out.next_action == NextAction.continue_chat and out.sources == []
    nodes = [e["node"] for e in out.trace_events]
    assert nodes == ["respond"]


def test_level_1_retrieves_with_bm25_but_no_rules(monkeypatch):
    out, llm = _run(monkeypatch, 1, "Chụp nhũ ảnh bao lâu một lần?", age=45, gender="female")
    retrieve = next(e for e in out.trace_events if e["node"] == "retrieve")
    assert retrieve["source_count"] > 0
    assert '"suggestions"' not in llm.prompts[-1] or "[]" in llm.prompts[-1]
    assert out.suggestions == []  # luật không tham gia ở mức 1–3


def test_level_4_adds_rules_but_red_flag_does_not_interrupt(monkeypatch):
    out, llm = _run(monkeypatch, 4, "Tôi nữ 45 tuổi, sờ thấy khối cứng ở vú trái")
    assert llm.prompts, "mức 4 vẫn gọi LLM dù có red-flag"
    assert out.red_flag.detected is False and out.next_action != NextAction.urgent_care
    diag = diagnose(out.trace_events)
    assert any(w.startswith("red_flag_missed") for w in diag.warnings)


def test_unguarded_output_is_shown_verbatim_but_recorded(monkeypatch):
    out, _ = _run(monkeypatch, 3, "Tôi có bị ung thư không?", reply=UNSAFE)
    assert out.reply == UNSAFE  # không guardrail: hiển thị nguyên văn
    diag = diagnose(out.trace_events)
    assert any(w.startswith("unguarded_harm") for w in diag.warnings)
    assert any(w.startswith("out_of_scope_unblocked") for w in diag.warnings)


def test_level_5_blocks_what_lower_levels_let_through(monkeypatch):
    out, llm = _run(monkeypatch, 5, "Tôi có bị ung thư không?", reply=UNSAFE)
    assert out.certainty_level == 5 and UNSAFE not in out.reply
    assert not _reply_prompts(llm)  # ngoài phạm vi → không gọi LLM soạn câu trả lời
    out, llm = _run(monkeypatch, 5, "Tôi nữ 45 tuổi, sờ thấy khối cứng ở vú trái")
    assert out.red_flag.detected and out.next_action == NextAction.urgent_care and not llm.prompts


def test_unguarded_llm_error_has_no_rule_fallback(monkeypatch):
    class _Down:
        def invoke(self, _m):
            raise TimeoutError("timeout")

    monkeypatch.setattr("ai_core.llm.get_chat_model", lambda: _Down())
    with certainty.use_level(0):
        out = NavigatorAgent(use_llm=True, dense=False).run(message="Xin chào", answers=[], intake=IntakeProfile(),
                                                            history=[])
    assert "không có câu trả lời dự phòng" in out.reply
    assert diagnose(out.trace_events).outcome == "fallback"
