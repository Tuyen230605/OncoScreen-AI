"""Tool: red-flag detector — RULE-BASED, chạy TRƯỚC mọi suy luận LLM (ràng buộc S3).

Nguồn rule: data/red_flags.json. Hai đường vào:
- câu trả lời bảng hỏi có question_id == code (vd. symptom_lump=true);
- văn bản tự do (chat, other_symptoms): so khớp pattern không dấu, bỏ qua câu phủ định ("không sờ thấy khối u")
  và mệnh đề có chủ ngữ là người thân ("mẹ tôi sờ thấy khối u" — được báo riêng qua `relative_codes_from_text`).
Cờ đã ghi nhận không bao giờ bị gỡ trong cùng phiên (fail-safe).
"""

from __future__ import annotations

import json
import re
import unicodedata
from collections import Counter
from functools import lru_cache

from ai_core.config import DATA_DIR
from ai_core.schemas import Answer, RedFlag, RedFlagResult
from ai_core.text import fold, is_negated, subject_is_relative
from ai_core.tools.care_guide import asks_where_or_when

_TRUTHY = {"true", "yes", "có", "co", "1"}
# Từ có dấu trùng dạng không dấu với triệu chứng: thay trước khi bỏ dấu ("vắng mặt" ≠ "vàng mắt";
# "mặt tôi hơi vàng vì nắng" ≠ "mắt tôi vàng"). Câu gõ không dấu "mat toi vang" vẫn coi là vàng mắt (an toàn).
_ACCENTED_HOMOGRAPHS = {"vắng mặt": "vang-mat", "mặt": "mặt_"}

# S2: chuẩn hoá trên văn bản ĐÃ bỏ dấu trước khi so pattern — từ tiếng Anh trộn câu, từ đồng nghĩa, lỗi gõ phổ biến.
_FOLDED_NORMALIZATIONS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"\bbleeding\b"), "chay mau"),
    (re.compile(r"\b(weight loss|lost weight|losing weight)\b"), "sut can"),
    # Thuật ngữ triệu chứng tiếng Anh của 7 nhóm red-flag (`red_flags.json`) → cụm tiếng Việt pattern đã có.
    (re.compile(r"\b(cough(s|ing|ed)? (up )?blood|hemoptysis)\b"), "ho ra mau"),
    (re.compile(r"\b(vomit(s|ing|ed)? (up )?blood|hematemesis)\b"), "non ra mau"),
    (re.compile(r"\b(blood (in|on) (my |the )?(stool|stools|poop|feces)|bloody (stool|stools))\b"), "phan co mau"),
    (re.compile(r"\b(blood in (my |the )?(urine|pee)|bloody urine|hematuria)\b"), "nuoc tieu co mau"),
    (re.compile(r"\b(black|tarry) (stool|stools|poop)\b"), "phan den"),
    (re.compile(r"\bnipple (discharge|bleeding)\b"), "num vu chay dich"),
    (re.compile(r"\b(jaundice|yellow(ish)? (skin|eyes))\b"), "vang da"),
    (re.compile(r"\b((difficulty|trouble|pain) (when )?swallowing|dysphagia)\b"), "nuot nghen"),
    (re.compile(r"\b(hoarse|hoarseness|hoarse voice)\b"), "khan tieng"),
    (re.compile(r"\b(lump|lumps|mass|nodule)\b"), "cuc"),
    (re.compile(r"\bbreast\b"), "vu"),
    (re.compile(r"\b(a few|several) (weeks|months)\b"), r"may \2"),
    (re.compile(r"\bweeks?\b"), "tuan"),
    (re.compile(r"\bmonths?\b"), "thang"),
    (re.compile(r"\bdi (toilet|wc|ve sinh)\b"), "di ngoai"),
    (re.compile(r"\b(ra|chay) huyet\b"), r"\1 mau"),
    # Tiếng Việt không có vần kết thúc bằng nguyên âm + "g" → gõ thiếu "n" ("vàg" → "vang", "nghẹg" → "nghen").
    (re.compile(r"(?<=[aeiouy])g\b"), "ng"),
)

_LETTERS = "abcdefghijklmnopqrstuvwxyz"

RED_FLAG_MESSAGE = (
    "Bạn có dấu hiệu cần được bác sĩ khám trực tiếp sớm. Hệ thống tạm dừng tư vấn tầm soát định kỳ "
    "để bạn ưu tiên đi khám. Điều này không có nghĩa là bạn mắc bệnh — chỉ là cần được đánh giá kỹ hơn."
)


@lru_cache(maxsize=1)
def _rules() -> dict[str, tuple[RedFlag, list[re.Pattern[str]]]]:
    raw = json.loads((DATA_DIR / "red_flags.json").read_text(encoding="utf-8"))
    return {r["code"]: (RedFlag.model_validate(r), [re.compile(p) for p in r.get("patterns", [])]) for r in raw}


@lru_cache(maxsize=1)
def _care_patterns() -> dict[str, list[re.Pattern[str]]]:
    """Mẫu rộng hơn, chỉ dùng khi câu hỏi nơi/thời điểm khám ("da vàng nên khám khoa nào"): lúc đó cụm danh từ trần là
    triệu chứng, không phải câu kiến thức ("khối u ở vú là gì")."""
    raw = json.loads((DATA_DIR / "red_flags.json").read_text(encoding="utf-8"))
    return {r["code"]: [re.compile(p) for p in r.get("care_patterns", [])] for r in raw}


def codes_from_answers(answers: list[Answer]) -> list[str]:
    rules = _rules()
    return [a.question_id for a in answers if a.question_id in rules and _is_truthy(a.value)]


def _prepare(text: str) -> str:
    low = unicodedata.normalize("NFC", text).casefold()
    for word, replacement in _ACCENTED_HOMOGRAPHS.items():
        low = low.replace(word, replacement)
    folded = fold(low)
    for pattern, replacement in _FOLDED_NORMALIZATIONS:
        folded = pattern.sub(replacement, folded)
    return folded


@lru_cache(maxsize=1)
def _typo_model() -> tuple[frozenset[str], Counter[str]]:
    """(âm tiết then chốt trong pattern red-flag, tần suất âm tiết bỏ dấu của kho văn bản dùng cho khôi phục dấu)."""
    from ai_core.tools.diacritics import get_restorer

    keys = frozenset(
        w for _, patterns in _rules().values() for p in patterns for w in re.findall(r"[a-z]{2,}", p.pattern)
    )
    freq: Counter[str] = Counter()
    for word, n in get_restorer().unigrams.items():
        freq[fold(word)] += n
    for key in keys:
        freq[key] += 1
    return keys, freq


def _edits1(word: str) -> set[str]:
    splits = [(word[:i], word[i:]) for i in range(len(word) + 1)]
    return (
        {a + b[1:] for a, b in splits if b}
        | {a + c + b[1:] for a, b in splits if b for c in _LETTERS}
        | {a + c + b for a, b in splits for c in _LETTERS}
    )


def typo_variants(folded: str) -> list[str]:
    """Sửa lỗi gõ MỘT ký tự ở âm tiết lạ ("ho ra mao" → "ho ra mau").

    Chỉ sửa âm tiết ≥ 3 chữ cái không có trong từ vựng; ứng viên là âm tiết cách 1 ký tự có tần suất CAO NHẤT trong kho
    (kênh nhiễu đơn giản), và chỉ giữ nếu đó là âm tiết then chốt của pattern red-flag. Nhờ chọn theo tần suất, "co cun
    tam soat" sửa thành "co can" (cần, phổ biến hơn) chứ không thành "co cuc" (cục). Mỗi biến thể chỉ sửa một âm tiết.
    """
    keys, freq = _typo_model()
    tokens = folded.split()
    out: list[str] = []
    for i, token in enumerate(tokens):
        if len(token) < 3 or not token.isalpha() or token in freq:
            continue
        neighbours = [w for w in _edits1(token) if w in freq]
        if not neighbours:
            continue
        best = max(neighbours, key=lambda w: (freq[w], w))
        if best in keys:
            out.append(" ".join([*tokens[:i], best, *tokens[i + 1:]]))
    return out


def _scan(text: str) -> tuple[list[str], list[str]]:
    """(mã của chính người nói, mã chỉ xuất hiện ở người thân). Không thấy gì → thử bản đã sửa lỗi gõ một ký tự."""
    folded = _prepare(text)
    own, relative = _scan_folded(folded)
    if not own and not relative:
        for variant in typo_variants(folded):
            own, relative = _scan_folded(variant)
            if own or relative:
                break
    return own, relative


def _scan_folded(folded: str) -> tuple[list[str], list[str]]:
    own: list[str] = []
    relative: list[str] = []
    asks_care = asks_where_or_when(folded)
    for code, (_, patterns) in _rules().items():
        extra = _care_patterns()[code] if asks_care else []
        matches = (m for pattern in [*patterns, *extra] for m in pattern.finditer(folded))
        hits = [m for m in matches if not is_negated(folded, m.start())]
        if any(not subject_is_relative(folded, m.start()) for m in hits):
            own.append(code)
        elif hits:
            relative.append(code)
    return own, relative


def codes_from_text(text: str) -> list[str]:
    return _scan(text)[0]


def relative_codes_from_text(text: str) -> list[str]:
    """Dấu hiệu cảnh báo người dùng kể về NGƯỜI THÂN — không ngắt luồng của người dùng nhưng cần nhắc đi khám."""
    return _scan(text)[1]


def flags_for_codes(codes: list[str]) -> list[RedFlag]:
    rules = _rules()
    return [rules[c][0] for c in dict.fromkeys(codes) if c in rules]


def result_for_codes(codes: list[str]) -> RedFlagResult:
    flags = flags_for_codes(codes)
    if not flags:
        return RedFlagResult(detected=False)
    flags.sort(key=lambda f: 0 if f.severity.value == "urgent" else 1)
    return RedFlagResult(detected=True, flags=flags, message=RED_FLAG_MESSAGE)


def detect_red_flags(answers: list[Answer], text: str | None = None) -> RedFlagResult:
    codes = codes_from_answers(answers)
    for a in answers:
        if isinstance(a.value, str) and a.question_id not in _rules():
            codes += codes_from_text(a.value)
    if text:
        codes += codes_from_text(text)
    return result_for_codes(codes)


def urgent_guidance(result: RedFlagResult) -> str:
    """Lời khuyên khám sớm dùng chung (Navigator, hỏi đáp bệnh nhân)."""
    lines = [result.message or RED_FLAG_MESSAGE] + [f"• {f.symptom}: {f.advice}" for f in result.flags]
    lines.append(
        "Bạn có thể đặt lịch khám ưu tiên ngay bên dưới, hoặc đến cơ sở y tế gần nhất. "
        "Nếu triệu chứng nặng lên đột ngột, hãy gọi cấp cứu 115."
    )
    return "\n".join(lines)


def _is_truthy(v: object) -> bool:
    if isinstance(v, str):
        return unicodedata.normalize("NFC", v).strip().casefold() in _TRUTHY
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return v == 1
    return v is True
