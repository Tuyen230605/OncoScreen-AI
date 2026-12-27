"""C1 — ngân sách ngữ cảnh: chọn mốc hồ sơ đưa vào prompt theo tầng, xác định (không dùng LLM để tóm tắt hồ sơ).

- Tầng 0 (không bao giờ bỏ, kể cả khi vượt ngân sách): mốc cảnh báo (`red_flag.detected`, `appointment.escalated`),
  kết luận bác sĩ gần nhất (`encounter.finalized`), mốc có triệu chứng cảnh báo trong văn bản, mốc nhắc tiền sử ung thư
  bản thân.
- Tầng 1: mốc nói về loại ung thư đang liên quan (gợi ý guideline hoặc câu hỏi).
- Tầng 2: mốc gần nhất.
- Phần còn lại: gộp thành MỘT dòng thống kê (số mốc theo loại, khoảng thời gian); phần này không bao giờ chứa
  mốc tầng 0.

Đếm token xấp xỉ theo số ký tự (tiếng Việt có dấu tách token dày hơn tiếng Anh → chia 3, thiên về đếm dư).
Hiệu chuẩn lại bằng `usage_metadata` khi có O1.
"""

from __future__ import annotations

import math
import re
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass, field

from ai_core.schemas import CancerType, ChatTurn, RecordEvent
from ai_core.text import fold
from ai_core.tools.eligibility import LABEL_VI
from ai_core.tools.red_flag_detector import codes_from_text

CHARS_PER_TOKEN = 3.0
# Ngân sách cho phần timeline hồ sơ trong prompt brief, và số mốc tối đa ngoài tầng 0.
BRIEF_EVENTS_TOKEN_BUDGET = 1200
BRIEF_MAX_OPTIONAL_EVENTS = 12
# Lịch sử hội thoại đưa vào prompt (Navigator, Copilot hỏi đáp).
HISTORY_TOKEN_BUDGET = 2000
HISTORY_MAX_TURNS = 8

SAFETY_KINDS = frozenset({"red_flag.detected", "appointment.escalated"})
LATEST_ONLY_SAFETY_KINDS = frozenset({"encounter.finalized"})  # kế hoạch đã duyệt gần nhất
# Kết luận bác sĩ là đánh giá lâm sàng, không quét lại thành triệu chứng cảnh báo (như copilot._NO_RED_FLAG_SCAN).
_NO_SYMPTOM_SCAN = frozenset({"encounter.finalized"})
_PERSONAL_HISTORY_MARKERS = tuple(
    fold(m) for m in ("tiền sử ung thư bản thân", "từng mắc ung thư", "từng bị ung thư", "đã điều trị ung thư")
)
# Khớp nguyên từ trên chữ thường CÒN DẤU: bỏ dấu thì "vú" → "vu" khớp "dịch vụ", "gan" khớp "gần".
_CANCER_PATTERNS: dict[CancerType, re.Pattern[str]] = {
    t: re.compile(r"(?<!\w)" + re.escape(label.removeprefix("ung thư ").strip()) + r"(?!\w)")
    for t, label in LABEL_VI.items()
    if t != CancerType.other
}


def estimate_tokens(text: str) -> int:
    return math.ceil(len(text) / CHARS_PER_TOKEN) if text else 0


def event_line(event: RecordEvent) -> str:
    return f"[{event.id}] {event.at:%Y-%m-%d} {event.kind}: {event.summary}"


def _has_personal_history(event: RecordEvent) -> bool:
    data = event.data or {}
    intake = data.get("intake") if isinstance(data.get("intake"), dict) else {}
    if data.get("personal_cancer_history") is True or intake.get("personal_cancer_history") is True:
        return True
    text = fold(event.summary)
    return any(m in text for m in _PERSONAL_HISTORY_MARKERS)


def safety_reason(event: RecordEvent, latest_finalized_id: str | None) -> str | None:
    """Lý do mốc thuộc tầng 0, hoặc None."""
    if event.kind in SAFETY_KINDS:
        return event.kind
    if event.kind in LATEST_ONLY_SAFETY_KINDS and event.id == latest_finalized_id:
        return "latest_plan"
    if event.kind not in _NO_SYMPTOM_SCAN and codes_from_text(event.summary):
        return "symptom_text"
    if _has_personal_history(event):
        return "personal_cancer_history"
    return None


def _mentions(event: RecordEvent, cancer_types: set[CancerType]) -> bool:
    data_types = {str(c) for c in (event.data or {}).get("cancer_types", [])}
    if data_types & {t.value for t in cancer_types}:
        return True
    text = event.summary.lower()
    return any(p.search(text) for t in cancer_types if (p := _CANCER_PATTERNS.get(t)))


@dataclass
class EventSelection:
    included: list[RecordEvent]
    omitted: list[RecordEvent]
    safety_ids: set[str] = field(default_factory=set)
    over_budget: bool = False

    def render(self) -> str:
        lines = [event_line(e) for e in self.included]
        if self.omitted:
            lines.append(omitted_summary(self.omitted))
        return "\n".join(lines)

    def trace_attrs(self) -> dict[str, int | bool]:
        return {
            "events_total": len(self.included) + len(self.omitted),
            "events_included": len(self.included),
            "events_summarized": len(self.omitted),
            "events_safety": len(self.safety_ids),
            "context_tokens": estimate_tokens(self.render()),
            "context_over_budget": self.over_budget,
        }


def omitted_summary(events: Iterable[RecordEvent]) -> str:
    events = list(events)
    counts = Counter(e.kind for e in events)
    kinds = ", ".join(f"{n} {kind}" for kind, n in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0])))
    start, end = min(e.at for e in events), max(e.at for e in events)
    return (
        f"[lược bớt] {len(events)} mốc khác từ {start:%Y-%m-%d} đến {end:%Y-%m-%d} ({kinds}); "
        "không có mốc cảnh báo hay kết luận bác sĩ gần nhất trong phần lược bớt — xem đầy đủ trên timeline."
    )


def select_events(
    events: list[RecordEvent],
    *,
    cancer_types: set[CancerType] | None = None,
    token_budget: int = BRIEF_EVENTS_TOKEN_BUDGET,
    max_optional: int = BRIEF_MAX_OPTIONAL_EVENTS,
) -> EventSelection:
    """Chọn mốc theo tầng; giữ thứ tự thời gian khi hiển thị. Tầng 0 luôn có mặt (có thể làm vượt ngân sách)."""
    finalized = [e for e in events if e.kind in LATEST_ONLY_SAFETY_KINDS]
    latest_finalized_id = max(finalized, key=lambda e: e.at).id if finalized else None
    safety = {e.id for e in events if safety_reason(e, latest_finalized_id)}
    chosen = set(safety)
    used = sum(estimate_tokens(event_line(e)) + 1 for e in events if e.id in safety)

    relevant = cancer_types or set()
    newest_first = sorted((e for e in events if e.id not in safety), key=lambda e: e.at, reverse=True)
    tier1 = [e for e in newest_first if relevant and _mentions(e, relevant)]
    tier2 = [e for e in newest_first if e not in tier1]
    optional = 0
    for event in [*tier1, *tier2]:
        cost = estimate_tokens(event_line(event)) + 1
        if optional >= max_optional or used + cost > token_budget:
            continue  # mốc ngắn hơn phía sau vẫn có thể vừa ngân sách
        chosen.add(event.id)
        used += cost
        optional += 1

    included = [e for e in events if e.id in chosen]
    omitted = [e for e in events if e.id not in chosen]
    if omitted:
        used += estimate_tokens(omitted_summary(omitted))
    return EventSelection(included=included, omitted=omitted, safety_ids=safety, over_budget=used > token_budget)


def clip_history(
    history: list[ChatTurn], *, token_budget: int = HISTORY_TOKEN_BUDGET, max_turns: int = HISTORY_MAX_TURNS
) -> list[ChatTurn]:
    """Giữ các lượt gần nhất vừa ngân sách; lượt quá dài bị cắt đuôi.

    An toàn: red-flag không phụ thuộc lịch sử hội thoại (Navigator giữ cờ trong `intake.symptom_codes`), nên cắt lịch sử
    không làm mất cảnh báo đã ghi nhận.
    """
    kept: list[ChatTurn] = []
    used = 0
    per_turn_cap = max(1, token_budget // 2)
    for turn in reversed(history[-max_turns:]):
        content = turn.content
        if estimate_tokens(content) > per_turn_cap:
            content = content[: int(per_turn_cap * CHARS_PER_TOKEN)] + " …"
        cost = estimate_tokens(content)
        if used + cost > token_budget:
            break
        kept.append(turn if content == turn.content else turn.model_copy(update={"content": content}))
        used += cost
    return list(reversed(kept))
