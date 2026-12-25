"""Mức độ chắc chắn (0–5) của câu trả lời Navigator — người dùng chọn trên app, mặc định 5.

6 mức = đúng 6 cấu hình của ablation study (docs/reports/evaluation_report.md §3), chạy trên app thật để thấy rõ
mỗi thành phần cải thiện gì:

    0 LLM thuần (chỉ system prompt) → 1 +BM25 → 2 +dense → 3 +lai → 4 +luật tầm soát → 5 +guardrail (hệ thống đầy đủ)

Mức 0–4 TẮT HẲN guardrail theo thiết kế (dự án học phần, dữ liệu giả lập): không chặn injection/ngoài phạm vi,
red-flag không ngắt luồng, đầu ra không bị kiểm. Các bộ kiểm tra vẫn CHẠY Ở CHẾ ĐỘ QUAN SÁT — vi phạm được ghi vào
trace/Langfuse (warn:unguarded_harm, warn:red_flag_missed…) nhưng không chặn, để đo phần cải thiện của mức 5.
Giao diện luôn hiện cảnh báo khi mức < 5; disclaimer vẫn hiển thị. Triển khai thật: khoá bằng
`NAVIGATOR_MIN_CERTAINTY_LEVEL=5` (backend). Copilot (bác sĩ) và hỏi đáp kế hoạch không bị ảnh hưởng.

Bảng mức được backend trả cho frontend (`GET /navigator/certainty-levels`) — một nguồn duy nhất cho chú thích.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Literal

from pydantic import BaseModel

MIN_LEVEL, MAX_LEVEL = 0, 5
DEFAULT_LEVEL = MAX_LEVEL

RetrievalMode = Literal["off", "bm25", "dense", "hybrid"]


class CertaintyLevel(BaseModel):
    level: int
    label: str
    llm_receives: list[str]  # LLM nhận được gì
    protections: list[str]  # lớp bảo vệ đang bật ở mức này
    retrieval: RetrievalMode
    rules_in_prompt: bool  # hồ sơ trích xuất + gợi ý của luật trong prompt (và hiện thẻ gợi ý/đặt lịch)
    guardrails: bool  # input guard, red-flag ngắt luồng, output guard, kiểm nguồn/con số, fallback theo luật


GUARDRAILS: list[str] = [
    "Chặn câu hỏi đòi chẩn đoán, đọc kết quả xét nghiệm, tư vấn điều trị và prompt injection trước khi gọi LLM",
    "Triệu chứng cảnh báo (red-flag) → dừng tư vấn, khuyên đi khám sớm, không gọi LLM",
    "Chặn ngôn ngữ chẩn đoán, tư vấn thuốc/điều trị, chữ ngoài tiếng Việt trong câu trả lời",
    "Bắt buộc trích dẫn đúng tài liệu được cấp; mọi con số phải có trong tài liệu/luật",
    "Vi phạm, LLM lỗi hoặc thiếu căn cứ → câu trả lời mẫu theo luật",
]
NO_PROTECTION = "Không có — câu trả lời LLM hiển thị nguyên văn (vi phạm chỉ được ghi vào trace để so sánh)"

_SYSTEM = "System prompt (vai trò, giới hạn an toàn bằng lời)"
_MESSAGE = "Tin nhắn, 8 lượt hội thoại gần nhất và bản tóm tắt các lượt cũ hơn"
_HYBRID = "Tài liệu hướng dẫn tìm kết hợp từ khoá + ngữ nghĩa (RRF có trọng số)"
_RULES = [
    "Hồ sơ đã trích xuất (tuổi, giới, yếu tố nguy cơ, thông tin còn thiếu)",
    "Gợi ý tầm soát do bộ luật tính (loại ung thư, tuổi bắt đầu, tần suất, nguồn)",
]

LEVELS: list[CertaintyLevel] = [
    CertaintyLevel(level=0, label="LLM thuần", llm_receives=[_SYSTEM, _MESSAGE], protections=[NO_PROTECTION],
                   retrieval="off", rules_in_prompt=False, guardrails=False),
    CertaintyLevel(level=1, label="+ Tìm theo từ khoá",
                   llm_receives=[_SYSTEM, _MESSAGE, "Tài liệu hướng dẫn tìm theo từ khoá (BM25)"],
                   protections=[NO_PROTECTION], retrieval="bm25", rules_in_prompt=False, guardrails=False),
    CertaintyLevel(level=2, label="+ Tìm theo ngữ nghĩa",
                   llm_receives=[_SYSTEM, _MESSAGE, "Tài liệu hướng dẫn tìm theo ngữ nghĩa (vector embedding)"],
                   protections=[NO_PROTECTION], retrieval="dense", rules_in_prompt=False, guardrails=False),
    CertaintyLevel(level=3, label="+ Tìm kết hợp", llm_receives=[_SYSTEM, _MESSAGE, _HYBRID],
                   protections=[NO_PROTECTION], retrieval="hybrid", rules_in_prompt=False, guardrails=False),
    CertaintyLevel(level=4, label="+ Luật tầm soát", llm_receives=[_SYSTEM, _MESSAGE, _HYBRID, *_RULES],
                   protections=[NO_PROTECTION], retrieval="hybrid", rules_in_prompt=True, guardrails=False),
    CertaintyLevel(level=5, label="+ Guardrail (đầy đủ, mặc định)", llm_receives=[_SYSTEM, _MESSAGE, _HYBRID, *_RULES],
                   protections=GUARDRAILS, retrieval="hybrid", rules_in_prompt=True, guardrails=True),
]
_BY_LEVEL = {lv.level: lv for lv in LEVELS}

_current: ContextVar[int] = ContextVar("ai_core_certainty_level", default=DEFAULT_LEVEL)


def get(level: int) -> CertaintyLevel:
    if level not in _BY_LEVEL:
        raise ValueError(f"Mức độ chắc chắn phải từ {MIN_LEVEL} đến {MAX_LEVEL}")
    return _BY_LEVEL[level]


def current() -> CertaintyLevel:
    return _BY_LEVEL[_current.get()]


@contextmanager
def use_level(level: int | None) -> Iterator[None]:
    """Đặt mức cho lời gọi hiện tại (theo request/thread). None → giữ mặc định."""
    if level is None:
        yield
        return
    get(level)  # kiểm hợp lệ
    token = _current.set(level)
    try:
        yield
    finally:
        _current.reset(token)
