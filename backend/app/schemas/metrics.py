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
    created_at: datetime
    diagnosis: RunDiagnosisOut | None = None  # lượt này kết thúc ra sao, hỏng ở bước nào, sửa phần nào

    model_config = {"from_attributes": True}

    @model_validator(mode="after")
    def _diagnose(self) -> AgentRunOut:
        if self.diagnosis is None:
            from ai_core.diagnostics import diagnose

            self.diagnosis = RunDiagnosisOut.model_validate(diagnose(self.events).to_dict())
        return self
