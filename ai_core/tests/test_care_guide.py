"""Dẫn đường đi khám: hỏi triệu chứng / khám ở đâu phải có khoa, thời điểm, dấu hiệu cấp cứu — và không chẩn đoán."""

import pytest

from ai_core.agents import navigator as nav_module
from ai_core.guardrails.safety import unsafe_output
from ai_core.mock import MockAgent
from ai_core.schemas import Gender, IntakeProfile
from ai_core.tools import care_guide
from ai_core.tools.patient_qa import answer_question
from ai_core.tools.red_flag_detector import codes_from_text, flags_for_codes


def _ask(message, **intake):
    return MockAgent().navigate(message=message, answers=[], intake=IntakeProfile(**intake), history=[])


@pytest.mark.parametrize(
    ("message", "department"),
    [
        ("tôi bị đau bụng nên khám khoa nào", "Tiêu hoá"),
        ("đau bụng 3 ngày nay có nên đi khám không", "Tiêu hoá"),
        ("tiểu buốt khám ở đâu", "Tiết niệu"),
        ("khàn tiếng khám khoa nào", "Tai Mũi Họng"),
        ("tôi bị ho", "Hô hấp"),
        ("tôi hay bị đau đầu", "Thần kinh"),
        ("u xơ tử cung khám khoa nào", "Phụ sản"),
        ("toi bi dau bung kham khoa nao", "Tiêu hoá"),
        ("tôi nên đi khám ở đâu", "Nội tổng quát"),
    ],
)
def test_symptom_question_gets_department_time_and_alarm_signs(message, department):
    reply = _ask(message)
    assert department in reply.reply and "Khi nào" in reply.reply and "115" in reply.reply
    assert not reply.insufficient_evidence and "tuổi, giới tính" not in reply.reply


def test_emergency_symptom_puts_115_first():
    assert _ask("đau ngực khó thở phải làm sao").reply.startswith("**Gọi 115")


@pytest.mark.parametrize("message", ["da vàng nên khám khoa nào", "khối u ở vú khám khoa nào", "mat vang kham o dau"])
def test_bare_red_flag_noun_phrase_counts_when_asking_where(message):
    reply = _ask(message)
    assert reply.red_flag.detected and "khoa" in reply.red_flag.flags[0].advice.lower()


@pytest.mark.parametrize("message", ["khối u ở vú là gì", "người da vàng có dễ bị ung thư da không", "lịch khám ở đâu"])
def test_bare_phrase_is_not_red_flag_in_knowledge_questions(message):
    assert codes_from_text(message) == []


def test_relative_red_flag_question_says_where_the_relative_should_go():
    reply = _ask("mẹ tôi bị vàng da thì khám ở đâu")
    assert not reply.red_flag.detected and "Gan mật" in reply.reply and "tuổi, giới tính" not in reply.reply


def test_screening_place_question_names_department_and_keeps_knowledge_part():
    assert "Phụ sản" in _ask("tầm soát ung thư cổ tử cung thì khám khoa nào").reply
    mixed = _ask("Xét nghiệm HPV là gì, làm ở đâu?")
    assert mixed.sources and "Phụ sản" in mixed.reply


def test_place_question_uses_own_suggestions_when_no_cancer_is_named():
    reply = _ask("tôi nên khám ở khoa nào", age=45, gender=Gender.male)
    assert "Tiêu hoá" in reply.reply and "đại trực tràng" in reply.reply


def test_refused_question_still_says_where_to_go():
    reply = _ask("PSA của tôi là 8, có phải ung thư không").reply
    assert "không thể chẩn đoán" in reply and "Tiết niệu" in reply


@pytest.mark.parametrize(
    "message", ["nội soi đại tràng có đau bụng không", "tôi không đau bụng", "Tầm soát ung thư là gì?"]
)
def test_other_questions_are_left_to_the_normal_flow(message):
    assert care_guide.answer(message) is None


def test_short_pain_is_not_reported_as_over_three_weeks_but_long_pain_is():
    assert not _ask("đau bụng 3 ngày nay có nên đi khám không").red_flag.detected
    assert _ask("tôi bị đau bụng 2 tháng nay").red_flag.detected
    assert not nav_module._is_short_pain("symptom_persistent_pain", [], "đau bụng âm ỉ hoài không hết")


def test_all_guidance_texts_pass_the_output_guard():
    raw, topics = care_guide._guide()
    codes = [r for r in care_guide.json.loads((care_guide.DATA_DIR / "red_flags.json").read_text(encoding="utf-8"))]
    texts = [care_guide.topic_text(t) for t in topics] + [care_guide._default_text()]
    texts += [f.advice for f in flags_for_codes([c["code"] for c in codes])]
    assert [t for t in texts if unsafe_output(t)] == []


def test_patient_without_plan_can_ask_where_to_go():
    answer = answer_question("Tôi bị đau bụng thì khám khoa nào?", None, use_llm=False)
    assert "Tiêu hoá" in answer.answer and not answer.insufficient_evidence
