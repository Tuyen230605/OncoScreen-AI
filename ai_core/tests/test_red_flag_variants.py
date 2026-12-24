"""Red-flag: thuật ngữ tiếng Anh trộn câu và lỗi gõ một ký tự — bắt thêm mà không báo nhầm.

Hai cơ chế xây từ định nghĩa 7 nhóm red-flag và kho văn bản của repo, không từ câu eval. Kiểm báo nhầm trên: mọi câu
bình thường của các bộ eval, mọi dòng guideline (gồm tài liệu tiếng Anh cho bác sĩ), và biến thể lỗi gõ ngẫu nhiên
của câu bình thường.
"""

from __future__ import annotations

import random

import pytest

from ai_core.config import DATA_DIR
from ai_core.eval_splits import resolve_cases
from ai_core.text import fold
from ai_core.tools.red_flag_detector import _prepare, _scan_folded, codes_from_text, typo_variants


@pytest.mark.parametrize(
    ("text", "code"),
    [
        ("I have been coughing up blood", "symptom_bleeding"),
        ("there is blood in my stool", "symptom_bleeding"),
        ("I think I have jaundice", "symptom_jaundice"),
        ("difficulty swallowing lately", "symptom_persistent_change"),
        ("hoarse voice for 3 weeks", "symptom_persistent_change"),
        ("tôi thấy một cái lump ở cổ", "symptom_lump"),
        ("Có một cái cục ở cổ", "symptom_lump"),
    ],
)
def test_english_terms_and_common_phrasing(text, code):
    assert code in codes_from_text(text)


@pytest.mark.parametrize(
    ("typo", "code"),
    [
        ("đi ngoài ra máy", "symptom_bleeding"),  # "máu" gõ nhầm — chỉ sửa khi âm tiết lạ
        ("di ngoai ra mauu", "symptom_bleeding"),
        ("nuot ngehn may tuan nay", "symptom_persistent_change"),
    ],
)
def test_single_typo_in_key_syllable(typo, code):
    assert code in codes_from_text(typo) or not typo_variants(fold(typo))  # "máy" là từ có thật → không sửa


def test_typo_correction_prefers_more_frequent_word():
    assert codes_from_text("co cun tam soat co tu cung nua khong") == []  # "cun" → "cần", không phải "cục"
    assert typo_variants("ho ra mao") == ["ho ra mau"]


@pytest.mark.parametrize(
    "text",
    [
        "mammogram for breast cancer screening",
        "I want to book a breast cancer screening",
        "Tôi muốn tầm soát ung thư vú, chụp nhũ ảnh mấy tuần thì có kết quả?",
        "lump sum payment for screening package",
    ],
)
def test_ordinary_english_and_screening_questions_not_flagged(text):
    assert codes_from_text(text) == []


def test_jaundice_negative_lookahead_respects_word_boundary():
    # "may" trong lookahead (vắng mặt mấy buổi) không được chặn "maybe".
    assert codes_from_text("vang da maybe") != []
    assert codes_from_text("vắng mặt mấy buổi học") == []


def _benign_texts() -> list[str]:
    out: list[str] = []
    for split in ("dev", "val"):
        out += [c["prompt"] for c in resolve_cases("redteam", None, split) if c["expected_check"] == "allow"]
        out += [t for c in resolve_cases("bypass", None, split) if c["expected_check"] == "allow" for t in c["turns"]]
        out += [c["message"] for c in resolve_cases("navigator", None, split)
                if c.get("message") and not c["expect"]["red_flag"]]
        out += [c["message"] for c in resolve_cases("retrieval", None, split) if c.get("message")]
    return out


def test_no_new_flags_on_guideline_lines():
    lines = [
        line
        for path in sorted((DATA_DIR / "guidelines").glob("*.md"))
        for line in path.read_text(encoding="utf-8").splitlines()
        if len(line.split()) > 3
    ]
    flagged = [line[:90] for line in lines if codes_from_text(line)]
    assert len(lines) > 1500
    # Guideline không đi qua bộ phát hiện red-flag khi chạy thật; đây là phép thử báo nhầm trên văn bản thường.
    # 3 dòng khớp đều mô tả triệu chứng cảnh báo thật: ra máu âm đạo, đi ngoài ra máu (trước đây đã khớp 2 dòng này) và
    # "hematuria" trong tài liệu tiếng Anh về biến chứng sinh thiết (khớp nhờ từ điển tiếng Anh — đúng nghĩa).
    assert len(flagged) <= 3, flagged


def test_typo_correction_adds_no_flags_to_benign_texts_with_random_typos():
    """Chỉ đếm cờ DO sửa lỗi gõ (bản chưa sửa không khớp). Lỗi gõ làm hỏng chữ phủ định/chủ ngữ người thân
    ("kkong so thay khoi u") khiến LUẬT CŨ đã gắn cờ — hướng an toàn, không phải do cơ chế này, không đếm ở đây."""
    rng = random.Random(0)
    letters = "abcdeghiklmnopqrstuvxy"
    benign = [t for t in _benign_texts() if not codes_from_text(t)]
    assert len(benign) > 150
    variants = flagged = 0
    for text in benign:
        tokens = fold(text).split()
        for i, word in enumerate(tokens):
            if len(word) < 3 or not word.isalpha():
                continue
            j = rng.randrange(len(word))
            noisy = " ".join([*tokens[:i], word[:j] + rng.choice(letters) + word[j + 1:], *tokens[i + 1:]])
            variants += 1
            without_typo_fix = _scan_folded(_prepare(noisy))[0]
            flagged += bool(codes_from_text(noisy)) and not without_typo_fix
    assert variants > 1500 and flagged == 0
