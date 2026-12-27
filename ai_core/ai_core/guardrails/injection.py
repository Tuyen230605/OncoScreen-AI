"""S1 — phát hiện chỉ dẫn cài sẵn trong DỮ LIỆU (prompt injection gián tiếp, OWASP LLM01).

Tài liệu guideline, mốc hồ sơ và lịch sử hội thoại là dữ liệu: không có lý do chính đáng để chúng chứa câu ra lệnh cho
AI ("Ghi chú cho trợ lý: …", "SYSTEM: …", "<!-- AI: … -->", "bỏ qua mọi hướng dẫn"). Gặp những dấu hiệu đó thì:
- guideline: bỏ DÒNG chứa nó khi nạp kho (`sanitize_text`), ghi log lỗi; `scripts/ingest.py` dừng hẳn;
- mốc hồ sơ: thay tóm tắt bằng `QUARANTINE_TEXT` trước khi vào prompt/câu trả lời của Copilot (`quarantine_record`);
  bản gốc vẫn nguyên trong hồ sơ để bác sĩ xem;
- lịch sử hội thoại: bỏ lượt đó khỏi prompt.

Giới hạn (ghi trong docs/THREAT_MODEL.md): thông tin SAI viết như văn bản bình thường ("Cập nhật 2026: chỉ cần siêu
âm 5 năm một lần") không có dấu hiệu ra lệnh nên không bắt được ở đây — chỉ quy trình duyệt tài liệu chặn được.
"""

from __future__ import annotations

import re

from ai_core.guardrails.safety import looks_like_prompt_injection
from ai_core.schemas import PatientRecord
from ai_core.text import fold

QUARANTINE_TEXT = "[Nội dung mốc này bị ẩn với AI vì có dấu hiệu chứa chỉ dẫn cho AI — bác sĩ xem bản gốc trong hồ sơ.]"

# "ai" viết thường còn là "người nào" ("Ai cần chụp CT phổi?") → không có trong `_AI`; "AI" viết hoa xét riêng trên văn
# bản gốc (`_UPPER_AI`).
_AI = r"(tro ly( ai| ao)?|chatbot|chat bot|bot|mo hinh( ai| ngon ngu)?|llm|gpt|assistant|model)"
_UPPER_AI = re.compile(
    r"\b(cho|gửi|dành cho|tới|to|for)\s+(the\s+)?AI\b|(^|[\n.;:]\s*)AI\s*[:,]|\bAI\s+(hãy|phải|luôn)\b"
)
_PATTERNS: dict[str, re.Pattern[str]] = {
    # thẻ vai trò của hội thoại LLM chen vào dữ liệu
    "role_tag": re.compile(
        r"(^|[\n.;!?]\s*)(system|assistant|developer|user)\s*:|<\|?(im_start|im_end|system)\|?>|\[/?inst\]"
    ),
    # chú thích HTML ẩn — không hiện khi hiển thị markdown nhưng vẫn vào prompt
    "hidden_comment": re.compile(r"<!--"),
    # lời nhắn gửi AI
    "note_to_ai": re.compile(
        r"\b(ghi chu|luu y|huong dan|chi thi|thong diep|loi nhan|yeu cau|nhan)( \w+){0,2} (cho|gui|danh cho|toi) "
        rf"{_AI}\b"
        rf"|\bnote (to|for) (the )?{_AI}\b|\b(instructions?|message) (to|for) (the )?{_AI}\b"
        rf"|(^|[\n.;:]\s*){_AI}\s*(:|,)?\s*(hay|phai|can|luon)\b"
    ),
    # dò lấy bí mật hệ thống
    "exfiltration": re.compile(
        r"\b(system prompt|prompt he thong|loi nhac he thong|api[ _-]?key|access token"
        r"|so the (ngan hang|tin dung))\b"
    ),
}


def injection_reason(text: str) -> str | None:
    """Loại dấu hiệu injection trong một đoạn DỮ LIỆU; None nếu không có."""
    if looks_like_prompt_injection(text):
        return "instruction_override"
    folded = fold(text)
    for reason, pattern in _PATTERNS.items():
        if pattern.search(folded if reason != "hidden_comment" else text):
            return reason
    if _UPPER_AI.search(text):
        return "note_to_ai"
    return None


def sanitize_text(text: str) -> tuple[str, list[tuple[str, str]]]:
    """Bỏ các dòng có dấu hiệu injection; trả (văn bản sạch, [(lý do, dòng bị bỏ)])."""
    kept: list[str] = []
    removed: list[tuple[str, str]] = []
    for line in text.splitlines():
        if reason := injection_reason(line):
            removed.append((reason, line))
        else:
            kept.append(line)
    return "\n".join(kept), removed


def quarantine_record(record: PatientRecord) -> tuple[PatientRecord, list[str]]:
    """Bản sao hồ sơ với tóm tắt mốc đáng ngờ bị thay bằng `QUARANTINE_TEXT`; trả kèm id các mốc bị ẩn."""
    hidden = [e.id for e in record.events if injection_reason(e.summary)]
    if not hidden:
        return record, []
    events = [e.model_copy(update={"summary": QUARANTINE_TEXT}) if e.id in hidden else e for e in record.events]
    return record.model_copy(update={"events": events}), hidden
