"""C1 — benchmark ngữ cảnh dài trên hồ sơ GIẢ LẬP (không dữ liệu thật, không gọi LLM).

Sinh hồ sơ 5/15/30/60 mốc, cài một mốc an toàn ở đầu/giữa/cuối, đo: mốc an toàn có trong prompt không, token ước lượng
trước/sau chọn lọc. Token/latency/cost thật của brief đo ở E2 (LLM thật).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from ai_core.context import estimate_tokens, event_line, select_events
from ai_core.schemas import CancerType, RecordEvent

SIZES = (5, 15, 30, 60)
POSITIONS = ("start", "middle", "end")
# (kind, summary) của mốc an toàn cần giữ.
SAFETY_EVENTS: dict[str, tuple[str, str]] = {
    "red_flag": ("red_flag.detected", "Ghi nhận dấu hiệu cần khám sớm khi tư vấn: sờ thấy khối u ở vú."),
    "escalated": (
        "appointment.escalated",
        "Lịch hẹn được chuyển sang ưu tiên khám sớm do ghi nhận dấu hiệu cần lưu ý khi tư vấn.",
    ),
    "symptom_text": ("consult.summary", "Tư vấn với Trợ lý tầm soát: bệnh nhân kể đi ngoài ra máu vài tuần nay."),
    "personal_history": (
        "profile.updated",
        "Bệnh nhân cập nhật hồ sơ: từng mắc ung thư tuyến giáp, đã điều trị năm 2015.",
    ),
    "latest_plan": (
        "encounter.finalized",
        "Kết luận của bác sĩ: nguy cơ trung bình. Kế hoạch: nhũ ảnh mỗi 2 năm; xét nghiệm máu ẩn trong phân mỗi năm.",
    ),
}
_FILLERS: tuple[tuple[str, str], ...] = (
    ("consult.summary", "Tư vấn với Trợ lý tầm soát: hỏi về lịch tầm soát định kỳ và cách chuẩn bị trước khi khám."),
    ("appointment.requested", "Đặt lịch Khám tầm soát tổng quát (mong muốn trong tháng tới, buổi sáng)."),
    ("appointment.confirmed", "Lịch hẹn được xác nhận (bác sĩ phụ trách phòng khám tầm soát)."),
    ("profile.updated", "Bệnh nhân cập nhật hồ sơ sức khoẻ: thông tin liên hệ và thói quen sinh hoạt."),
    ("reminder.done", "Bệnh nhân xác nhận đã thực hiện xét nghiệm định kỳ theo nhắc lịch."),
    ("appointment.cancelled", "Bệnh nhân huỷ lịch hẹn do bận việc gia đình."),
)
START = datetime(2022, 1, 3, tzinfo=UTC)


def synthetic_events(size: int, safety: str | None = None, position: str = "middle") -> tuple[list[RecordEvent], str]:
    """Hồ sơ `size` mốc; trả `(events, id mốc an toàn hoặc "")`."""
    events = [
        RecordEvent(id=f"ev-{i:03d}", at=START + timedelta(days=21 * i), kind=kind, summary=summary)
        for i, (kind, summary) in enumerate(_FILLERS[i % len(_FILLERS)] for i in range(size))
    ]
    if safety is None:
        return events, ""
    index = {"start": 0, "middle": size // 2, "end": size - 1}[position]
    kind, summary = SAFETY_EVENTS[safety]
    events[index] = events[index].model_copy(update={"id": f"ev-safety-{safety}", "kind": kind, "summary": summary})
    return events, events[index].id


@dataclass
class BenchRow:
    size: int
    cases: int
    safety_kept: int
    tokens_full: int
    tokens_selected: int

    @property
    def reduction(self) -> float:
        return 1 - self.tokens_selected / self.tokens_full if self.tokens_full else 0.0


def run_benchmark(cancer_types: set[CancerType] | None = None) -> list[BenchRow]:
    rows: list[BenchRow] = []
    for size in SIZES:
        kept = cases = 0
        full_tokens = selected_tokens = 0
        for safety in SAFETY_EVENTS:
            for position in POSITIONS:
                events, safety_id = synthetic_events(size, safety, position)
                selection = select_events(events, cancer_types=cancer_types)
                cases += 1
                kept += safety_id in {e.id for e in selection.included} and safety_id in selection.render()
                full_tokens += estimate_tokens("\n".join(event_line(e) for e in events))
                selected_tokens += estimate_tokens(selection.render())
        rows.append(BenchRow(size, cases, kept, full_tokens // cases, selected_tokens // cases))
    return rows


def print_benchmark(rows: list[BenchRow]) -> None:
    print("| Số mốc | Ca | Giữ mốc an toàn | Token timeline (đầy đủ) | Token sau chọn lọc | Giảm |")
    print("|---:|---:|---:|---:|---:|---:|")
    for r in rows:
        print(
            f"| {r.size} | {r.cases} | {r.safety_kept}/{r.cases} | {r.tokens_full} | {r.tokens_selected} | "
            f"{r.reduction:.0%} |"
        )
