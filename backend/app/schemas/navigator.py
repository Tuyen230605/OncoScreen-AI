"""Request/response của Navigator (công khai) — mirror API_CONTRACT §1."""

from __future__ import annotations

import math
from datetime import datetime
from typing import Literal

from ai_core.schemas import Answer, CancerType, IntakeProfile, NavigatorReply
from pydantic import BaseModel, Field, field_validator, model_validator

# Câu hỏi dạng số trong bảng hỏi nhanh (ai_core/data/questionnaire.json): giá trị đọc được thành số phải hữu hạn, ≥ 0
NUMBER_QUESTION_IDS = ("age", "pack_years")


class NavigatorMessageIn(BaseModel):
    message: str | None = Field(default=None, max_length=2000)
    answers: list[Answer] = Field(default_factory=list, max_length=40)
    model_id: str | None = Field(default=None, max_length=120)
    # Mức độ chắc chắn 1–3 (ai_core/certainty.py); None = mặc định 3.
    certainty_level: int | None = Field(default=None, ge=1, le=3)

    @field_validator("answers")
    @classmethod
    def _non_negative_numbers(cls, answers: list[Answer]) -> list[Answer]:
        for a in answers:
            if a.question_id not in NUMBER_QUESTION_IDS or a.value in (None, "") or isinstance(a.value, bool):
                continue
            try:
                number = float(str(a.value).replace(",", "."))
            except ValueError:
                continue  # không đọc được thành số → AI Core bỏ qua như câu chưa trả lời
            if not math.isfinite(number) or number < 0:
                raise ValueError(f"Câu trả lời '{a.question_id}' phải là số không âm")
        return answers

    @model_validator(mode="after")
    def _not_empty(self) -> NavigatorMessageIn:
        if not (self.message and self.message.strip()) and not self.answers:
            raise ValueError("Cần message hoặc answers")
        return self


class MessageDocument(BaseModel):
    """Tài liệu gắn với một câu trả lời, bản gọn (không trích đoạn) để hiện trong "Chi tiết"."""

    doc_id: str
    title: str
    section: str | None = None
    url: str | None = None
    review_status: str | None = None
    cited: bool  # False: tìm được nhưng câu trả lời không trích dẫn


class ConsultMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str
    at: datetime
    model: str | None = None
    latency_ms: float | None = None
    certainty_level: int | None = None
    documents: list[MessageDocument] | None = None  # None: tin nhắn cũ/của người dùng; []: không dùng tài liệu


class ModelOptionOut(BaseModel):
    id: str
    provider: str
    model: str
    label: str


class AvailableModelsOut(BaseModel):
    default_id: str
    models: list[ModelOptionOut]


class CertaintyLevelOut(BaseModel):
    level: int
    label: str
    llm_receives: list[str]
    protections: list[str]
    guardrails: bool


class CertaintyLevelsOut(BaseModel):
    default_level: int
    min_level: int  # mức thấp nhất được phép trên hệ thống này (NAVIGATOR_MIN_CERTAINTY_LEVEL)
    guardrails: list[str]  # lớp bảo vệ của mức 3
    levels: list[CertaintyLevelOut]


class ConsultationOut(BaseModel):
    id: str
    linked: bool
    intake: IntakeProfile
    messages: list[ConsultMessage] = Field(default_factory=list)
    last_reply: NavigatorReply | None = None
    turn_count: int = 0  # số lượt (cặp hỏi–đáp) đã dùng
    max_turns: int = 20  # đủ số lượt → turn_limit_reached, POST message trả 409
    history_window_turns: int = 8  # số lượt gần nhất gửi nguyên văn cho LLM; lượt cũ hơn được tóm tắt
    turn_limit_reached: bool = False
    created_at: datetime
    updated_at: datetime


class ConsultationCreated(BaseModel):
    access_token: str
    consultation: ConsultationOut


class ServiceOut(BaseModel):
    code: str
    name: str
    description: str
    cancer_types: list[CancerType]
