"""Tool: dẫn đường đi khám — triệu chứng → khám khoa nào, khi nào, khi nào phải cấp cứu (data/care_guide.json).

Đây KHÔNG phải chẩn đoán: chỉ nói nơi và thời điểm gặp bác sĩ, không nêu bệnh. Dùng luật thay vì LLM vì câu trả lời
không có guideline để trích nguồn (LLM trả lời đúng vẫn bị guard loại "uncited"). Dấu hiệu cảnh báo (red_flag_detector)
luôn được xét trước; bảng này xử lý phần còn lại.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from functools import lru_cache

from ai_core.config import DATA_DIR
from ai_core.schemas import CancerType
from ai_core.text import fold, is_negated, mentioned_cancer_types

CARE_GUIDE_FILE = DATA_DIR / "care_guide.json"
NOT_DIAGNOSIS_VI = "Mình không xác định được nguyên nhân qua trò chuyện; bác sĩ sẽ khám để tìm."
ASK_SYMPTOM_VI = (
    "Nếu bạn đang có triệu chứng, hãy cho mình biết triệu chứng gì và kéo dài bao lâu để mình gợi ý nên khám khoa nào."
)

_WHERE = re.compile(
    r"\b(khoa|chuyen khoa|phong kham|benh vien|bac si|co so y te) nao\b|\b(khoa|chuyen khoa) gi\b|"
    r"\b(kham|tam soat|sang loc|xet nghiem|chup|noi soi|sinh thiet|sieu am|kiem tra|lam)\b( \w+){0,8} "
    r"(o dau|cho nao)\b|"
    r"\b(di|den) (dau|cho nao)( \w+){0,2} (kham|kiem tra|tam soat)\b"
)
_WHEN = re.compile(
    r"\b(co )?(nen|can|phai) (di |den )?(gap bac si|kham|benh vien)\b|\b(khi nao|bao gio|luc nao)( \w+){0,4} kham\b|"
    r"\b(co sao|co nguy hiem|nguy hiem)( \w+){0,2} khong\b|\b(phai|nen|can) lam (sao|gi)\b|\blam sao\b"
)
_OWN_SYMPTOM = re.compile(
    r"\b(toi|minh|em|tui|con|chau|bi|hay|dang|may (hom|ngay|tuan)|hom nay|dao nay|gan day)\b"
)
# Hỏi về cách làm/lợi hại của tầm soát ("nội soi có đau bụng không") → để RAG trả lời, không phải kể triệu chứng.
_PROCEDURE = re.compile(r"\b(tam soat|sang loc|noi soi|xet nghiem|sinh thiet|nhu anh|chup|tac hai|ung thu)\b")
_EXPLAIN = re.compile(
    r"\b(la gi|the nao|bao nhieu|bao lau|khi nao|may tuoi|chuan bi|tai sao|vi sao|co dau)\b"
)
_CHRONIC = re.compile(
    r"\b(tuan|thang|nam nay|keo dai|dai dang|lien tuc|hoai|mai|suot|am i|lau|khong (het|khoi|giam|do)|tang dan)\b"
)


@dataclass(frozen=True)
class CareTopic:
    code: str
    label: str
    department: str
    when: str
    alarm: str
    emergency: bool
    patterns: tuple[re.Pattern[str], ...]


@dataclass(frozen=True)
class CareAnswer:
    text: str
    code: str
    # False: câu hỏi còn phần kiến thức ("HPV là gì, làm ở đâu") → nối vào sau câu trả lời thường, không thay thế.
    complete: bool = True


@lru_cache(maxsize=1)
def _guide() -> tuple[dict, list[CareTopic]]:
    raw = json.loads(CARE_GUIDE_FILE.read_text(encoding="utf-8"))
    topics = [CareTopic(**{**t, "patterns": tuple(re.compile(p) for p in t["patterns"])}) for t in raw["topics"]]
    return raw, topics


def asks_where_or_when(folded: str) -> bool:
    return bool(_WHERE.search(folded) or _WHEN.search(folded))


def is_chronic(text: str) -> bool:
    return bool(_CHRONIC.search(fold(text)))


def match_topic(text: str) -> CareTopic | None:
    """Triệu chứng đầu tiên khớp, bỏ qua câu phủ định ("không đau bụng")."""
    folded = fold(text)
    for topic in _guide()[1]:
        if any(not is_negated(folded, m.start()) for p in topic.patterns for m in p.finditer(folded)):
            return topic
    return None


def topic_text(topic: CareTopic) -> str:
    lines = [f"**Nên khám ở:** {topic.department}.", f"**Khi nào:** {topic.when}."]
    alarm = f"**Gọi 115 hoặc đến cấp cứu ngay nếu:** {topic.alarm}."
    lines = [alarm, *lines] if topic.emergency else [*lines, alarm]
    return "\n".join([*lines, NOT_DIAGNOSIS_VI])


def _default_text() -> str:
    d = _guide()[0]["default"]
    return "\n".join([
        f"**Nên khám ở:** {d['department']}.",
        f"**Khi nào:** {d['when']}.",
        f"**Gọi 115 hoặc đến cấp cứu ngay nếu:** {d['alarm']}.",
        ASK_SYMPTOM_VI,
    ])


def screening_text(cancer_types: list[CancerType]) -> str:
    from ai_core.tools.eligibility import LABEL_VI

    departments = _guide()[0]["screening_departments"]
    known = [c for c in dict.fromkeys(cancer_types) if c.value in departments]
    return "\n".join(f"**Khám, tầm soát {LABEL_VI[c]} ở:** {departments[c.value]}." for c in known)


def answer(message: str | None, suggested: list[CancerType] | None = None) -> CareAnswer | None:
    """Câu trả lời "khám ở đâu, khi nào"; None nếu tin nhắn không hỏi/kể điều đó."""
    if not message:
        return None
    folded = fold(message)
    where = bool(_WHERE.search(folded))
    topic = match_topic(message)
    about_self = asks_where_or_when(folded) or _OWN_SYMPTOM.search(folded)
    if topic and about_self and (where or not _PROCEDURE.search(folded)):
        return CareAnswer(topic_text(topic), topic.code)
    if not where:
        return None
    named = [CancerType(c) for c in sorted(mentioned_cancer_types(message))]
    if text := screening_text(named or suggested or []):
        return CareAnswer(text, "screening", complete=not _EXPLAIN.search(folded))
    return CareAnswer(_default_text(), "default", complete=not _EXPLAIN.search(folded))


def redirect(message: str) -> str:
    """Nơi khám cho câu bị từ chối (đòi chẩn đoán, đọc kết quả, kê thuốc): từ chối nhưng vẫn chỉ chỗ đi tiếp."""
    if topic := match_topic(message):
        return topic_text(topic)
    if text := screening_text([CancerType(c) for c in sorted(mentioned_cancer_types(message))]):
        return text + "\nNếu đã có kết quả, bạn mang theo khi đi khám để bác sĩ đọc trực tiếp."
    return ""
