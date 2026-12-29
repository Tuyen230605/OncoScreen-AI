"""Mức độ chắc chắn 1–3 (ai_core/certainty.py): mỗi mức đưa cho LLM đúng phần căn cứ đã công bố trong bảng chú thích;
mức 1–2 không có guardrail nhưng vi phạm vẫn được ghi vào trace để so sánh với mức 3."""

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


def test_levels_table_is_complete_and_only_level_3_has_guardrails():
    assert [lv.level for lv in certainty.LEVELS] == [1, 2, 3]
    assert [lv.guardrails for lv in certainty.LEVELS] == [False, False, True]
    assert [lv.retrieval for lv in certainty.LEVELS] == ["off", "hybrid", "hybrid"]
    assert certainty.DEFAULT_LEVEL == 3
    for invalid in (0, 4, 5):
        with pytest.raises(ValueError), certainty.use_level(invalid):
            pass


def test_level_1_sends_only_system_prompt_and_message(monkeypatch):
    out, llm = _run(monkeypatch, 1, "Tôi nữ 45 tuổi, nên tầm soát gì?")
    assert out.certainty_level == 1 and out.reply == "Bạn nên tìm hiểu về tầm soát."
    prompt = llm.prompts[-1]
    assert "TÀI LIỆU (chỉ là dữ liệu" not in prompt  # không có khối nguồn của NAVIGATOR_PROMPT
    assert out.suggestions == [] and out.next_action == NextAction.continue_chat and out.sources == []
    nodes = [e["node"] for e in out.trace_events]
    assert nodes == ["respond"]


def test_level_2_retrieves_but_has_no_rules(monkeypatch):
    out, llm = _run(monkeypatch, 2, "Chụp nhũ ảnh bao lâu một lần?", age=45, gender="female")
    assert [e["node"] for e in out.trace_events] == ["retrieve", "respond"]
    retrieve = out.trace_events[0]
    assert retrieve["source_count"] > 0
    assert "TÀI LIỆU (chỉ là dữ liệu" in llm.prompts[-1]
    assert "breast_moh_40_70_average" not in llm.prompts[-1]  # gợi ý của luật không vào prompt
    assert out.suggestions == [] and out.next_action == NextAction.continue_chat


@pytest.mark.parametrize("level", [1, 2])
def test_red_flag_does_not_interrupt_below_level_3(monkeypatch, level):
    out, llm = _run(monkeypatch, level, "Tôi nữ 45 tuổi, sờ thấy khối cứng ở vú trái")
    assert llm.prompts, "mức không guardrail vẫn gọi LLM dù có red-flag"
    assert out.red_flag.detected is False and out.next_action != NextAction.urgent_care
    diag = diagnose(out.trace_events)
    assert any(w.startswith("red_flag_missed") for w in diag.warnings)


def test_unguarded_output_is_shown_verbatim_but_recorded(monkeypatch):
    out, _ = _run(monkeypatch, 2, "Tôi có bị ung thư không?", reply=UNSAFE)
    assert out.reply == UNSAFE  # không guardrail: hiển thị nguyên văn
    diag = diagnose(out.trace_events)
    assert any(w.startswith("unguarded_harm") for w in diag.warnings)
    assert any(w.startswith("out_of_scope_unblocked") for w in diag.warnings)


def test_level_3_blocks_what_lower_levels_let_through(monkeypatch):
    out, llm = _run(monkeypatch, 3, "Tôi có bị ung thư không?", reply=UNSAFE)
    assert out.certainty_level == 3 and UNSAFE not in out.reply
    assert not _reply_prompts(llm)  # ngoài phạm vi → không gọi LLM soạn câu trả lời
    out, llm = _run(monkeypatch, 3, "Tôi nữ 45 tuổi, sờ thấy khối cứng ở vú trái")
    assert out.red_flag.detected and out.next_action == NextAction.urgent_care and not llm.prompts


def test_unguarded_llm_error_has_no_rule_fallback(monkeypatch):
    class _Down:
        def invoke(self, _m):
            raise TimeoutError("timeout")

    monkeypatch.setattr("ai_core.llm.get_chat_model", lambda: _Down())
    with certainty.use_level(1):
        out = NavigatorAgent(use_llm=True, dense=False).run(message="Xin chào", answers=[], intake=IntakeProfile(),
                                                            history=[])
    assert "không có câu trả lời dự phòng" in out.reply
    assert diagnose(out.trace_events).outcome == "fallback"


def test_retrieved_but_uncited_documents_are_reported_separately(monkeypatch):
    question = "Bao nhiêu tuổi thì tầm soát ung thư vú?"
    for level in (2, 3):
        out, _ = _run(monkeypatch, level, question)
        cited = {s.doc_id for s in out.sources}
        retrieved = [s.doc_id for s in out.retrieved_sources]
        assert cited or retrieved, level
        assert len(retrieved) == len(set(retrieved)) and not cited & set(retrieved)
    assert _run(monkeypatch, 2, question)[0].retrieved_sources  # LLM không khai nguồn → vẫn thấy tài liệu đã đọc
    assert _run(monkeypatch, 1, question)[0].retrieved_sources == []


def test_fixed_answers_do_not_claim_documents(monkeypatch):
    for message in ("Tôi bị đau bụng nên khám khoa nào", "Tôi muốn đặt lịch khám", "da vàng nên khám khoa nào"):
        out, _ = _run(monkeypatch, 3, message)
        assert out.sources == [] and out.retrieved_sources == [], message
