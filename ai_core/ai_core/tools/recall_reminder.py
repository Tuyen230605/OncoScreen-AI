"""Tool: recall reminder — sinh nội dung nhắc lịch (backend scheduler gọi khi reminder đến hạn)."""

from __future__ import annotations

from datetime import date

from ai_core.schemas import CancerType

_LABEL = {
    CancerType.breast: "ung thư vú",
    CancerType.cervical: "ung thư cổ tử cung",
    CancerType.colorectal: "ung thư đại trực tràng",
    CancerType.liver: "ung thư gan",
    CancerType.lung: "ung thư phổi",
    CancerType.prostate: "ung thư tuyến tiền liệt",
    CancerType.other: "sức khoẻ tổng quát",
}


FOLLOW_UP_METHOD = "Tái khám"


def is_follow_up(cancer_type: CancerType, method: str) -> bool:
    """Lịch tái khám do bác sĩ hẹn (không thuộc kế hoạch tầm soát định kỳ, không lặp chu kỳ)."""
    return cancer_type == CancerType.other and method.startswith(FOLLOW_UP_METHOD)


def build_reminder_message(
    cancer_type: CancerType, method: str, due_date: date, patient_name: str | None = None
) -> str:
    who = f"{patient_name}, " if patient_name else ""
    if is_follow_up(cancer_type, method):
        return (
            f"{who}đã đến lịch {method[0].lower()}{method[1:]} — dự kiến {due_date:%d/%m/%Y}. "
            "Hãy đặt lịch khám để gặp bác sĩ. Đây là lịch hẹn do bác sĩ đặt, không phải chẩn đoán."
        )
    return (
        f"{who}đã đến lịch tầm soát {_LABEL.get(cancer_type, cancer_type.value)} "
        f"({method}) — dự kiến {due_date:%d/%m/%Y}. Hãy liên hệ cơ sở y tế để đặt lịch. "
        "Đây là nhắc nhở theo kế hoạch bác sĩ đã duyệt, không phải chẩn đoán."
    )
