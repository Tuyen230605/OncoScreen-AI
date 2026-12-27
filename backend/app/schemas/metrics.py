from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field, model_validator


class AgentIssueOut(BaseModel):
    reason: str
    count: int
    stage: str
    component: str


class RunDiagnosisOut(BaseModel):
    outcome: str
    stage: str | None = None
    reason: str | None = None
    component: str | None = None
    hint: str | None = None
    bottleneck: str | None = None
    bottleneck_share: float = 0.0
    warnings: list[str] = Field(default_factory=list)
    needs_attention: bool = False


class AlertOut(BaseModel):
    code: str
    severity: str  # warning | critical
    message: str


class DoctorReviewOut(BaseModel):
    doctor_id: str
    finalized: int
    unedited_rate: float
    fast_unedited_rate: float
    review_seconds_p50: float


class MetricsOut(BaseModel):
    consultations: int
    linked_consultations: int
    red_flag_consultations: int
    booking_suggested: int
    appointments_by_status: dict[str, int]
    encounters_finalized: int
    plans_edited_by_doctor: int
    agent_runs: int
    agent_fallback_rate: float
    agent_insufficient_rate: float
    agent_latency_ms_p50: float
    agent_latency_ms_p95: float
    # Chẩn đoán gộp từ trace (ai_core.diagnostics): kết cục và vấn đề cần sửa, xếp theo tần suất.
    agent_outcomes: dict[str, int] = Field(default_factory=dict)
    agent_issues: list[AgentIssueOut] = Field(default_factory=list)
    # O1 — kinh tế. Chi phí chỉ cộng lượt đã biết giá; cost_known_ratio = tỉ lệ lượt gọi LLM có giá.
    llm_runs: int = 0
    llm_calls_per_request: float = 0.0
    tokens_per_request_p50: float = 0.0
    tokens_per_request_p95: float = 0.0
    usage_estimated_ratio: float = 0.0
    cost_usd_total: float = 0.0
    cost_known_ratio: float = 1.0
    cost_per_request: float = 0.0
    cost_per_successful_task: float = 0.0
    cost_per_patient_journey: float = 0.0
    # O3 — lỗi LLM (rơi về fallback vì provider), tách khỏi guard chặn nội dung.
    llm_error_rate: float = 0.0
    llm_errors_by_reason: dict[str, int] = Field(default_factory=dict)
    # C-4: lớp red-flag ngữ nghĩa — off | not_loaded | on | unavailable (unavailable kèm cảnh báo)
    red_flag_semantic: str | None = None
    alerts: list[AlertOut] = Field(default_factory=list)
    # H1 — automation bias (chỉ đo, Q8) và toàn vẹn phê duyệt
    review_seconds_p50: float = 0.0
    approved_unedited_rate: float = 0.0
    fast_unedited_rate: float = 0.0  # duyệt < 30 s và không sửa
    review_by_doctor: list[DoctorReviewOut] = Field(default_factory=list)
    approval_integrity_mismatches: int = 0


class AgentRunOut(BaseModel):
    id: str
    agent: str
    trace_id: str
    patient_id: str | None
    latency_ms: float
    generator: str | None
    red_flag: bool
    next_action: str | None
    insufficient_evidence: bool
    guard_blocked: bool
    events: list[dict[str, Any]] = Field(default_factory=list)
    model: str | None = None
    prompt_version: str | None = None
    llm_calls: int | None = None
    input_tokens: int | None = None
    output_tokens: int | None = None
    usage_estimated: bool | None = None
    cost_usd: float | None = None
    fallback_reason: str | None = None
    created_at: datetime
    diagnosis: RunDiagnosisOut | None = None  # lượt này kết thúc ra sao, hỏng ở bước nào, sửa phần nào

    model_config = {"from_attributes": True}

    @model_validator(mode="after")
    def _diagnose(self) -> AgentRunOut:
        if self.diagnosis is None:
            from ai_core.diagnostics import diagnose

            self.diagnosis = RunDiagnosisOut.model_validate(diagnose(self.events).to_dict())
        return self
