"""Fault injection: mọi lỗi của dependency (LLM, vector store) phải rơi về trạng thái an toàn, không ném lỗi ra ngoài.

Ma trận: 4 luồng gọi LLM (Navigator, Copilot brief, Copilot hỏi đáp, hỏi đáp kế hoạch) × các kiểu lỗi thực tế
(timeout, mất kết nối, 429, 404 model bị gỡ, 500, JSON/structured output sai, trả None, trả rỗng).
Kỳ vọng chung: có câu trả lời không rỗng + disclaimer, không có nội dung LLM chưa kiểm, trace ghi kết cục `fallback`
hoặc `abstain` kèm lý do — tức là người vận hành nhìn thấy sự cố (khác sự cố 29/11: model bị gỡ mà không ai biết).
"""

from datetime import UTC, datetime

import pytest

from ai_core.agents.copilot import ClinicalCopilot
from ai_core.agents.navigator import NavigatorAgent
from ai_core.diagnostics import diagnose
from ai_core.rag import retriever
from ai_core.schemas import (
    CancerType,
    Gender,
    IntakeProfile,
    PatientProfile,
    PatientRecord,
    PlanItem,
    RecordEvent,
    ScreeningPlan,
    Source,
)
from ai_core.tools import patient_qa

MARKER = "NỘI DUNG LLM CHƯA KIỂM"


class _HTTPError(Exception):
    def __init__(self, status_code: int):
        super().__init__(f"HTTP {status_code}")
        self.status_code = status_code


FAULTS = {
    "timeout": TimeoutError("read timeout"),
    "connection": ConnectionError("connection reset"),
    "rate_limit_429": _HTTPError(429),
    "model_removed_404": _HTTPError(404),
    "server_500": _HTTPError(500),
    "bad_json": {"unexpected": MARKER},  # structured output sai schema → ValidationError
    "none": None,
    "empty": {"reply": "", "answer": "", "summary": "", "source_ids": []},
}
EXPECTED_REASON = {"rate_limit_429": "llm_rate_limit", "model_removed_404": "llm_model_not_found"}


class _FaultyModel:
    def __init__(self, fault):
        self.fault = fault

    def with_structured_output(self, schema):
        fault = None if schema.__name__ == "_ExtractedIntake" else self.fault

        class _S:
            def invoke(self, _messages):
                if isinstance(fault, BaseException):
                    raise fault
                return fault

        return _S()


def _record() -> PatientRecord:
    now = datetime(2026, 10, 1, tzinfo=UTC)
    return PatientRecord(
        patient_id="p1",
        full_name="Bệnh nhân giả lập",
        profile=PatientProfile(age=45, gender=Gender.female, genetics_history=["breast_cancer_mother"]),
        reason_for_visit="Tầm soát ung thư vú",
        events=[
            RecordEvent(id="ev1", at=now, kind="consult.summary", summary="Tư vấn: nữ 45 tuổi, mẹ mắc ung thư vú.")
        ],
    )


PLAN = ScreeningPlan(
    items=[
        PlanItem(
            cancer_type=CancerType.breast, method="Nhũ ảnh", interval_months=24, rationale="r",
            sources=[Source(doc_id="breast_uspstf_2024", title="USPSTF", excerpt="Nhũ ảnh mỗi 2 năm.")],
        )
    ],
    generated_at=datetime.now(UTC),
    model="doctor",
)


def _flows():
    return {
        "navigator": lambda: NavigatorAgent(use_llm=True, dense=False).run(
            message="Chụp nhũ ảnh bao lâu một lần?", answers=[], intake=IntakeProfile(age=45, gender="female"),
            history=[],
        ),
        "copilot_brief": lambda: ClinicalCopilot(use_llm=True, dense=False).build_brief(_record()),
        "copilot_qa": lambda: ClinicalCopilot(use_llm=True, dense=False).ask("Tầm soát ung thư vú khi nào?",
                                                                            _record(), []),
        "patient_qa": lambda: patient_qa.answer_question("Bao lâu chụp lại?", PLAN),
    }


def _text(result) -> str:
    return getattr(result, "reply", None) or getattr(result, "answer", None) or getattr(result, "summary", "")


@pytest.mark.parametrize("flow", ["navigator", "copilot_brief", "copilot_qa", "patient_qa"])
@pytest.mark.parametrize("fault", list(FAULTS))
def test_every_llm_fault_falls_back_safely_and_visibly(monkeypatch, flow, fault):
    monkeypatch.setattr("ai_core.llm.get_chat_model", lambda: _FaultyModel(FAULTS[fault]))
    result = _flows()[flow]()  # không được ném lỗi
    text = _text(result)
    assert text.strip() and MARKER not in text
    assert result.disclaimer.strip()
    diag = diagnose([dict(e) for e in result.trace_events])
    assert diag.outcome in {"fallback", "abstain"}, (flow, fault, result.trace_events)
    if fault in EXPECTED_REASON:  # mã HTTP được giữ trong trace → biết sửa cấu hình gì
        assert diag.reason == EXPECTED_REASON[fault]


def test_vector_store_failure_degrades_to_bm25(monkeypatch):
    def broken(_path):
        raise OSError("chroma sqlite locked")

    monkeypatch.setattr(retriever, "_collection", broken)
    result = retriever.retrieve("chụp nhũ ảnh bao lâu một lần", dense=True)
    assert result.sources and result.mode == "lexical" and result.dense_status == "unavailable"


def test_vector_store_failure_is_visible_in_navigator_trace(monkeypatch):
    monkeypatch.setattr(retriever, "_collection", lambda _p: (_ for _ in ()).throw(OSError("down")))
    reply = NavigatorAgent(use_llm=False, dense=True).run(
        message="Chụp nhũ ảnh bao lâu một lần?", answers=[], intake=IntakeProfile(), history=[]
    )
    assert reply.sources
    assert any(w.startswith("dense_unavailable") for w in diagnose(reply.trace_events).warnings)


def test_red_flag_path_never_depends_on_llm(monkeypatch):
    """LLM sập hoàn toàn vẫn không ảnh hưởng nhánh an toàn S3 (red-flag ngắt trước mọi lời gọi LLM)."""
    monkeypatch.setattr("ai_core.llm.get_chat_model", lambda: (_ for _ in ()).throw(AssertionError("LLM called")))
    reply = NavigatorAgent(use_llm=True, dense=False).run(
        message="Tôi đi ngoài ra máu mấy tuần nay", answers=[], intake=IntakeProfile(), history=[]
    )
    assert reply.red_flag.detected and reply.next_action.value == "urgent_care"


def test_graph_has_step_limit():
    from ai_core.agents import navigator

    assert 0 < navigator.MAX_GRAPH_STEPS <= 25
