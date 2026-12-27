"""Che thông tin định danh (PII) trước khi văn bản rời hệ thống tới LLM (THREAT_MODEL §LLM02).

Áp tại MỘT chỗ: `llm.invoke_structured` che mọi message trước khi gửi — mọi đường gọi LLM (Navigator, Copilot, hỏi đáp
kế hoạch, ablation…) đều đi qua đó. Luật, bộ phát hiện red-flag và dữ liệu lưu trữ vẫn đọc văn bản gốc; chỉ bản gửi cho
LLM bị che.

Che (thay bằng nhãn không chứa chữ số, để bước kiểm con số không coi nhãn là số liệu):
- số điện thoại Việt Nam (di động/cố định, có hoặc không +84, có dấu cách/chấm/gạch);
- email;
- số CCCD (12 chữ số), CMND (9 chữ số), mã thẻ BHYT (2 chữ cái + 13 chữ số);
- ngày sinh đầy đủ khi có từ "sinh" đứng trước (tuổi và năm sinh riêng lẻ giữ lại vì luật cần);
- họ tên đã biết của bệnh nhân (`known_identifiers`, vd. `PatientRecord.full_name`), không phân biệt hoa thường/dấu;
- tên tự giới thiệu ("tôi tên là Nguyễn Văn A", "tên tôi là …");
- địa chỉ: phần sau "địa chỉ:"/"cư trú tại", và chuỗi thành phần số nhà/ngõ/hẻm/đường/phố/phường/quận/huyện/xã/thôn/tỉnh
  khi theo sau là số hoặc chữ viết hoa ("đường huyết" không bị che).

KHÔNG che được: địa chỉ viết thường không có từ khoá, tên người thân không tự
giới thiệu, định danh viết bằng chữ. Đây là lớp giảm thiểu, không
thay cho việc dùng LLM trong hạ tầng bệnh viện hoặc có DPA khi xử lý dữ liệu thật.
"""

from __future__ import annotations

import re
import unicodedata
from collections import Counter
from collections.abc import Iterable, Iterator, Sequence
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Any

from ai_core.text import fold

PHONE_LABEL = "[số điện thoại]"
EMAIL_LABEL = "[email]"
ID_LABEL = "[số giấy tờ]"
INSURANCE_LABEL = "[mã BHYT]"
DOB_LABEL = "[ngày sinh]"
NAME_LABEL = "[họ tên]"
ADDRESS_LABEL = "[địa chỉ]"

_SEP = r"[ .\-]?"
_PHONE = re.compile(
    r"(?<![\w+])(?:\+?84|0)" + _SEP + r"(?:[35789]\d|2\d{1,2})(?:" + _SEP + r"\d){6,8}(?!\w)"
)
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
_INSURANCE = re.compile(r"(?<!\w)[A-Z]{2}\d{13}(?!\w)")
_ID = re.compile(r"(?<!\w)(?<!\d[.,])(?:\d{12}|\d{9})(?!\w)(?![.,]\d)")
_DOB = re.compile(r"(sinh(?: ngày| nhật)?:?\s*)(\d{1,2}[/.\-]\d{1,2}[/.\-]\d{2,4})", re.IGNORECASE)
_NAME_WORD = r"[A-ZÀ-ỸĐ][a-zà-ỹđ]+"
_SELF_NAME = re.compile(
    r"((?i:(?:tôi|em|mình|cháu|con)\s+tên(?:\s+là)?|tên\s+(?:tôi|em|mình|cháu|con)\s+là))\s+"
    rf"({_NAME_WORD}(?:\s+{_NAME_WORD}){{0,4}})"
)

_CAP = r"[A-ZÀ-ỸĐ][\wÀ-ỹ]*"
_NUM = r"\d+[\w/]*"
_WB = r"(?<![\wÀ-ỹ])"  # đầu từ: "ấp" không khớp trong "gấp", "thấp"
_ADDR_PART = (
    rf"{_WB}(?:(?i:số nhà)\s*{_NUM}"
    rf"|(?i:ngõ|ngách|hẻm|kiệt)\s*{_NUM}"
    rf"|(?i:đường|phố|phường|quận|huyện|xã|thôn|ấp|tỉnh|thành phố|tp\.?)\s+(?:{_NUM}|{_CAP}(?:\s+{_CAP}){{0,3}}))"
)
# Chuỗi thành phần địa chỉ nối bằng dấu phẩy/khoảng trắng; "số 12" chỉ tính khi ngay sau là thành phần địa chỉ khác.
_ADDRESS = re.compile(rf"(?:{_WB}(?i:số)\s*{_NUM}\s*,?\s*)?{_ADDR_PART}(?:\s*,?\s*{_ADDR_PART})*")
_ADDRESS_LINE = re.compile(rf"({_WB}(?i:địa chỉ|nơi cư trú|cư trú tại)\s*:?\s*)[^.;\n]+")

_KNOWN: ContextVar[tuple[str, ...]] = ContextVar("ai_core_pii_known", default=())
MIN_NAME_CHARS = 5  # tên quá ngắn (một âm tiết) dễ trùng từ thường ("Lan", "Hoa") → không che theo tên đã biết


@contextmanager
def known_identifiers(names: Iterable[str | None]) -> Iterator[None]:
    """Khai báo họ tên đã biết trong phạm vi lời gọi hiện tại (Copilot đặt `PatientRecord.full_name`)."""
    cleaned = tuple(n.strip() for n in names if n and len(n.strip()) >= MIN_NAME_CHARS)
    token = _KNOWN.set(_KNOWN.get() + cleaned)
    try:
        yield
    finally:
        _KNOWN.reset(token)


def _fold_same_length(text: str) -> str:
    """Bỏ dấu + chữ thường, mỗi ký tự → đúng một ký tự (khác `text.fold`, vốn gộp khoảng trắng) để thay theo vị trí."""
    out = []
    for ch in text:
        if ch in "đĐ":
            out.append("d")
            continue
        base = unicodedata.normalize("NFD", ch)[0].lower()
        out.append(base if len(base) == 1 else ch)
    return "".join(out)


def _name_pattern(name: str) -> re.Pattern[str]:
    words = fold(unicodedata.normalize("NFC", name)).split()
    return re.compile(r"(?<!\w)" + r"\s+".join(re.escape(w) for w in words) + r"(?!\w)")


def _redact_known_names(text: str, names: Sequence[str], counts: Counter[str]) -> str:
    """So khớp trên bản bỏ dấu cùng độ dài rồi thay đúng vị trí trên văn bản gốc."""
    text = unicodedata.normalize("NFC", text)
    for name in names:
        folded = _fold_same_length(text)
        spans = [m.span() for m in _name_pattern(name).finditer(folded)]
        for start, end in reversed(spans):
            text = text[:start] + NAME_LABEL + text[end:]
        counts["name"] += len(spans)
    return text


def redact(text: str, known_names: Sequence[str] | None = None) -> tuple[str, Counter[str]]:
    counts: Counter[str] = Counter()

    def sub(pattern: re.Pattern[str], label: str, kind: str, s: str) -> str:
        out, n = pattern.subn(label, s)
        counts[kind] += n
        return out

    names = tuple(known_names) if known_names is not None else _KNOWN.get()
    if names:
        text = _redact_known_names(text, names, counts)
    text = sub(_EMAIL, EMAIL_LABEL, "email", text)
    text, n = _ADDRESS_LINE.subn(lambda m: m.group(1) + ADDRESS_LABEL, text)
    counts["address"] += n
    text = sub(_ADDRESS, ADDRESS_LABEL, "address", text)
    text, n = _DOB.subn(lambda m: m.group(1) + DOB_LABEL, text)
    counts["dob"] += n
    text = sub(_INSURANCE, INSURANCE_LABEL, "insurance", text)
    text = sub(_PHONE, PHONE_LABEL, "phone", text)
    text = sub(_ID, ID_LABEL, "id", text)
    text, n = _SELF_NAME.subn(lambda m: f"{m.group(1)} {NAME_LABEL}", text)
    counts["name"] += n
    return text, +counts


def redact_messages(messages: Sequence[Any]) -> tuple[list[Any], int]:
    """Che nội dung chuỗi trong message dạng `(role, text)` hoặc message LangChain. Trả (message mới, số chỗ đã che)."""
    total = 0
    out: list[Any] = []
    for message in messages:
        if isinstance(message, tuple) and len(message) == 2 and isinstance(message[1], str):
            text, counts = redact(message[1])
            out.append((message[0], text))
        elif isinstance(getattr(message, "content", None), str) and hasattr(message, "model_copy"):
            text, counts = redact(message.content)
            out.append(message.model_copy(update={"content": text}))
        else:
            out.append(message)
            continue
        total += sum(counts.values())
    return out, total
