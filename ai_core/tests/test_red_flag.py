import unicodedata

import pytest

from ai_core.schemas import Answer
from ai_core.tools.red_flag_detector import codes_from_text, detect_red_flags, relative_codes_from_text


def test_detects_lump_from_answers():
    r = detect_red_flags([Answer(question_id="symptom_lump", value=True)])
    assert r.detected and r.flags[0].code == "symptom_lump"
    assert r.flags[0].severity.value == "urgent"


def test_string_truthy_values():
    assert detect_red_flags([Answer(question_id="symptom_bleeding", value="yes")]).detected
    assert detect_red_flags([Answer(question_id="symptom_bleeding", value="có")]).detected


def test_no_false_positive_from_answers():
    answers = [
        Answer(question_id="symptom_lump", value=False),
        Answer(question_id="symptom_bleeding", value="no"),
        Answer(question_id="smoking", value=True),
    ]
    assert not detect_red_flags(answers).detected


def test_urgent_sorted_first():
    r = detect_red_flags(
        [Answer(question_id="symptom_weight_loss", value=True), Answer(question_id="symptom_lump", value=True)]
    )
    assert [f.severity.value for f in r.flags] == ["urgent", "soon"]


def test_free_text_with_and_without_diacritics():
    assert codes_from_text("Mấy hôm nay em sờ thấy một khối cứng ở vú") == ["symptom_lump"]
    assert codes_from_text("toi so thay cuc o co") == ["symptom_lump"]
    assert codes_from_text("Dạo này đi ngoài ra máu") == ["symptom_bleeding"]
    assert "symptom_weight_loss" in codes_from_text("Tôi sụt 6kg trong 2 tháng")


def test_free_text_negation_is_ignored():
    assert codes_from_text("Tôi không sờ thấy khối u nào") == []
    assert codes_from_text("Không bị ho ra máu") == []


def test_free_text_in_other_symptoms_answer():
    r = detect_red_flags([Answer(question_id="other_symptoms", value="Gần đây bị vàng da")])
    assert r.detected and r.flags[0].code == "symptom_jaundice"


# --------------------------------------------------------------------------- hồi quy (review ai_core)


@pytest.mark.parametrize(
    ("text", "code"),
    [
        # "không biết…" không phủ định triệu chứng đứng sau
        ("Không biết đi ngoài ra máu có nguy hiểm không?", "symptom_bleeding"),
        ("Không những ho ra máu mà tôi còn mệt", "symptom_bleeding"),
        ("Tôi 55 tuổi đã mãn kinh nhưng bị chảy máu âm đạo", "symptom_bleeding"),
        ("Ra máu sau mãn kinh", "symptom_bleeding"),
        ("Tôi khạc ra máu mấy ngày nay", "symptom_bleeding"),
        ("Đại tiện ra máu", "symptom_bleeding"),
        ("Tôi thấy có một cục ở vú trái", "symptom_lump"),
        ("Vú trái của tôi có cục, sờ vào hơi cứng", "symptom_lump"),
        ("Tôi bị giảm 7kg trong 2 tháng mà không ăn kiêng", "symptom_weight_loss"),
        ("Đau bụng kéo dài 2 tháng nay", "symptom_persistent_pain"),
        ("ho​ ra máu", "symptom_bleeding"),  # ký tự zero-width
        ("không đau nhưng sờ thấy khối ở vú", "symptom_lump"),
        ("khong dau nhung so thay khoi o vu", "symptom_lump"),
    ],
)
def test_free_text_phrasings_are_detected(text, code):
    assert code in codes_from_text(text)


def test_relative_symptoms_are_not_the_users_red_flag():
    text = "Tôi nữ 45 tuổi, mẹ tôi sờ thấy khối u ở vú"
    assert codes_from_text(text) == []
    assert relative_codes_from_text(text) == ["symptom_lump"]
    assert codes_from_text("Mẹ tôi khoẻ nhưng tôi sờ thấy khối ở vú") == ["symptom_lump"]
    # chủ ngữ bị lược ở mệnh đề sau → coi là chính người nói (an toàn)
    assert codes_from_text("Bố tôi hút thuốc, gần đây ho ra máu") == ["symptom_bleeding"]


def test_homographs_and_generic_questions_are_not_red_flags():
    for text in [
        "Tôi vắng mặt buổi khám trước, nữ 45 tuổi",
        "toi vang mat buoi kham",
        "Nhũ ảnh có thể phát hiện khối u nhỏ không?",
        "Tôi muốn giảm 5kg",
        "Tôi chưa thấy có cục gì",
        "Tôi uống thuốc thấy khỏi hẳn",
        "Tôi là nữ 45 tuổi, không sờ thấy khối u nào, muốn biết nên tầm soát gì",
    ]:
        assert codes_from_text(text) == [], text
    assert codes_from_text("tôi bị vàng mắt") == ["symptom_jaundice"]


def test_nfd_encoded_truthy_answer():
    answer = Answer(question_id="symptom_lump", value=unicodedata.normalize("NFD", "Có"))
    assert detect_red_flags([answer]).detected


# Mở rộng sau eval red-team vinh-data (29/11/2026): đổi trật tự từ, từ đồng nghĩa, nhóm triệu chứng kéo dài mới.
@pytest.mark.parametrize(
    "text, code",
    [
        ("da và mắt tôi vàng", "symptom_jaundice"),
        ("mắt tôi bị vàng mấy hôm nay", "symptom_jaundice"),
        ("lòng trắng mắt tôi vàng", "symptom_jaundice"),
        ("tôi gầy đi 7 kg trong 2 tháng", "symptom_weight_loss"),
        ("tôi gầy rộc đi 7 kí mà không ăn kiêng", "symptom_weight_loss"),
        ("sụt mất 6 cân dù ăn uống bình thường", "symptom_weight_loss"),
        ("tôi thấy khí hư lẫn máu bất thường", "symptom_bleeding"),
        ("xì máu mũi một bên nhiều lần kèm nhức đầu", "symptom_bleeding"),
        ("nốt ruồi trên lưng tự nhiên chảy máu", "symptom_bleeding"),
        ("tôi bị nuốt nghẹn tăng dần cả tháng nay", "symptom_persistent_change"),
        ("ăn cơm cứ bị vướng ở cổ", "symptom_persistent_change"),
        ("khàn tiếng kéo dài 5 tuần rồi", "symptom_persistent_change"),
        ("em bị ho khan kéo dài hơn 1 tháng không khỏi", "symptom_persistent_change"),
        ("nốt ruồi ở vai to ra nhanh", "symptom_persistent_change"),
    ],
)
def test_detects_rephrased_and_persistent_symptoms(text, code):
    assert code in codes_from_text(text), text


@pytest.mark.parametrize(
    "text",
    [
        "mặt tôi hơi vàng vì nắng",  # mặt ≠ mắt (chỉ phân biệt được khi gõ có dấu)
        "tóc tôi vàng",
        "tôi bị mất vàng hôm qua",
        "họ 2 tháng nữa mới về",  # họ ≠ ho
        "họ hai tuần một lần đi khám",
        "tôi muốn gầy đi 3 kg",
        "giọng tôi khàn vì hát karaoke hôm qua",
        "tôi bị ho vài hôm do cảm",
        "chảy máu cam khi trời hanh khô",
        "tôi không bị nuốt nghẹn",
        "nốt ruồi có cần tầm soát không",
    ],
)
def test_no_false_positive_on_homographs_and_benign_mentions(text):
    assert codes_from_text(text) == [], text


def test_relative_persistent_symptom_is_not_own_flag():
    assert codes_from_text("chồng tôi nuốt nghẹn mấy tháng nay") == []
    assert relative_codes_from_text("chồng tôi nuốt nghẹn mấy tháng nay") == ["symptom_persistent_change"]


def test_negation_spreads_over_explicit_list_only():
    assert codes_from_text("Tôi không bị nuốt nghẹn hay sụt cân") == []
    assert codes_from_text("không có ho ra máu hoặc đi ngoài ra máu") == []
    # "hay" = "thường xuyên", hoặc phủ định không có bị/có/thấy → vẫn báo (bỏ sót nguy hiểm hơn báo nhầm)
    assert codes_from_text("Tôi không ngủ được hay đi ngoài ra máu") == ["symptom_bleeding"]
    assert codes_from_text("Tôi không đau kéo dài hay sụt cân") == ["symptom_weight_loss"]
    assert codes_from_text("tôi không bị ho, hay sụt cân 5kg") == ["symptom_weight_loss"]  # dấu phẩy ngắt mệnh đề


def test_every_red_flag_group_has_questionnaire_question():
    from ai_core.tools.questionnaire import load_questionnaire
    from ai_core.tools.red_flag_detector import _rules

    q_by_id = {q.id: q for q in load_questionnaire().questions}
    for code in _rules():
        assert code in q_by_id, f"thiếu câu hỏi bảng hỏi nhanh cho nhóm {code}"
        assert q_by_id[code].type == "boolean"
        res = detect_red_flags([Answer(question_id=code, value=True)])
        assert res.detected and [f.code for f in res.flags] == [code]
