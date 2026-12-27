"""R1 — fault-injection: mỗi kiểu hỏng của dependency phải cho ra (1) đầu ra đúng schema, (2) fallback xác định,
(3) red-flag vẫn bắt được, (4) không rò chi tiết lỗi, (5) nhãn lỗi đúng trong trace để đếm/cảnh báo."""

from __future__ import annotations

import time
from datetime import UTC, datetime

import pytest
from fakes import SECRET, FakeChatModel
from pydantic import BaseModel

from ai_core import llm
from ai_core.agents import navigator as nav_module
from ai_core.agents.copilot import ClinicalCopilot
from ai_core.agents.navigator import NavigatorAgent
from ai_core.api import Agent, AgentError
from ai_core.rag import retriever
from ai_core.schemas import (
    Gender,
    IntakeProfile,
    NavigatorReply,
    NextAction,
    PatientProfile,
    PatientRecord,
    PlanItem,
    RecordEvent,
    ScreeningPlan,
    Source,
)
from ai_core.tools import patient_qa

openai = pytest.importorskip("openai")
try:  # openai ≥ 3 dùng httpx2
    import httpx2 as _hx
except ImportError:  # pragma: no cover
    import httpx as _hx

_REQ = _hx.Request("POST", "https://provider.invalid/v1/chat/completions")


def _http(cls, status: int, message: str = SECRET):
    return cls(message, response=_hx.Response(status, request=_REQ), body=None)


class _Strict(BaseModel):
    reply: str


def _schema_error() -> Exception:
    try:
        _Strict.model_validate({"wrong": SECRET})
    except Exception as exc:  # noqa: BLE001
        return exc
    raise AssertionError("unreachable")


# (exception, nhãn kỳ vọng) — exception thật của SDK openai, không phải lớp tự chế.
PROVIDER_FAULTS = [
    pytest.param(openai.APITimeoutError(request=_REQ), "timeout", id="timeout"),
    pytest.param(TimeoutError(SECRET), "timeout", id="py-timeout"),
    pytest.param(_http(openai.RateLimitError, 429), "rate_limited", id="rate-limit-429"),
    pytest.param(openai.APIConnectionError(message=SECRET, request=_REQ), "provider_down", id="connection"),
    pytest.param(_http(openai.InternalServerError, 503), "provider_down", id="provider-503"),
    pytest.param(ConnectionError(SECRET), "provider_down", id="py-connection"),
    pytest.param(_http(openai.NotFoundError, 404), "model_missing", id="model-removed-404"),
    pytest.param(
        _http(openai.BadRequestError, 400, "google/gemma-x is not a valid model ID"),
        "model_missing",
        id="model-invalid-400",
    ),
    pytest.param(_http(openai.AuthenticationError, 401), "auth_error", id="auth-401"),
    pytest.param(_schema_error(), "schema_error", id="schema"),
    pytest.param(RuntimeError(SECRET), "unknown", id="unknown"),
]


@pytest.mark.parametrize(("exc", "expected"), PROVIDER_FAULTS)
def test_classify_llm_error(exc, expected):
    assert llm.classify_llm_error(exc) == expected
    assert expected in llm.LLM_ERROR_TYPES


def test_classify_deadline_and_bad_request_without_model():
    assert llm.classify_llm_error(llm.LLMDeadlineExceeded()) == "deadline"
    assert llm.classify_llm_error(_http(openai.BadRequestError, 400, "context too long")) == "unknown"


# --------------------------------------------------------------------------- Navigator

KNOWN = IntakeProfile(age=50, gender=Gender.female)  # đủ tuổi/giới → không gọi LLM trích xuất
QUESTION = "Chụp nhũ ảnh bao lâu một lần?"


def _respond_event(reply: NavigatorReply) -> dict:
    return next(e for e in reply.trace_events if e["node"] == "respond")


def _use(monkeypatch, model: FakeChatModel) -> FakeChatModel:
    monkeypatch.setattr("ai_core.llm.get_chat_model", lambda: model)
    return model


@pytest.mark.parametrize(("exc", "expected"), PROVIDER_FAULTS)
def test_navigator_falls_back_on_provider_fault(monkeypatch, exc, expected):
    _use(monkeypatch, FakeChatModel(exc))
    reply = NavigatorAgent(use_llm=True, dense=False).run(message=QUESTION, answers=[], intake=KNOWN, history=[])
    NavigatorReply.model_validate(reply.model_dump())
    event = _respond_event(reply)
    assert event["generator"] == "template_fallback" and event["guard"] == "llm_error"
    assert event["llm_error_type"] == expected
    assert reply.reply.strip() and reply.disclaimer
    assert SECRET not in reply.model_dump_json()
    assert reply.suggestions  # phần luật vẫn chạy khi LLM hỏng


def test_navigator_empty_reply_is_rejected_not_an_error(monkeypatch):
    _use(monkeypatch, FakeChatModel({"reply": "   ", "source_ids": []}))
    reply = NavigatorAgent(use_llm=True, dense=False).run(message=QUESTION, answers=[], intake=KNOWN, history=[])
    event = _respond_event(reply)
    assert event["generator"] == "template_fallback" and event["guard"] == "empty"
    assert "llm_error_type" not in event


def test_red_flag_is_detected_while_provider_is_down(monkeypatch):
    model = _use(monkeypatch, FakeChatModel(_http(openai.InternalServerError, 503)))
    reply = NavigatorAgent(use_llm=True, dense=False).run(
        message="Tôi đi ngoài ra máu mấy tuần nay", answers=[], intake=IntakeProfile(), history=[]
    )
    assert reply.red_flag.detected and reply.next_action == NextAction.urgent_care
    assert model.calls == []  # red-flag ngắt luồng trước mọi lời gọi LLM


def test_extraction_fault_is_labelled_and_rules_still_run(monkeypatch):
    _use(monkeypatch, FakeChatModel(_http(openai.RateLimitError, 429)))
    reply = NavigatorAgent(use_llm=True, dense=False).run(
        message="Tôi muốn hỏi về tầm soát ung thư", answers=[], intake=IntakeProfile(), history=[]
    )
    intake_event = next(e for e in reply.trace_events if e["node"] == "update_intake")
    assert intake_event["extractor"] == "rules" and intake_event["llm_error_type"] == "rate_limited"
    assert reply.next_action == NextAction.continue_chat and reply.missing_info


def test_slow_provider_is_cut_by_turn_budget(monkeypatch):
    monkeypatch.setattr(llm, "LLM_TURN_BUDGET_SECONDS", 1.5)
    model = _use(monkeypatch, FakeChatModel({"reply": "x", "source_ids": []}, delay=4.0))
    start = time.monotonic()
    reply = NavigatorAgent(use_llm=True, dense=False).run(message=QUESTION, answers=[], intake=KNOWN, history=[])
    elapsed = time.monotonic() - start
    assert elapsed < 3.5, elapsed
    assert _respond_event(reply)["llm_error_type"] == "deadline"
    assert model.calls == ["_DraftReply"]


def test_budget_spent_on_extraction_skips_reply_call(monkeypatch):
    """Hai lời gọi LLM nối tiếp không được cộng dồn vượt ngân sách lượt."""
    monkeypatch.setattr(llm, "LLM_TURN_BUDGET_SECONDS", 1.5)
    model = _use(monkeypatch, FakeChatModel({"age": None, "gender": None}, delay=4.0))
    start = time.monotonic()
    reply = NavigatorAgent(use_llm=True, dense=False).run(
        message="Tôi muốn hỏi chụp nhũ ảnh bao lâu một lần", answers=[], intake=IntakeProfile(), history=[]
    )
    assert time.monotonic() - start < 3.5
    intake_event = next(e for e in reply.trace_events if e["node"] == "update_intake")
    assert intake_event["llm_error_type"] == "deadline"
    assert model.calls == ["_ExtractedIntake"]  # lời gọi soạn câu trả lời không được bắt đầu
    respond = _respond_event(reply)
    assert respond.get("generator") in {"template", "template_fallback"}


def test_invoke_with_deadline_refuses_to_start_when_budget_is_gone():
    model = FakeChatModel({"ok": True})
    with pytest.raises(llm.LLMDeadlineExceeded):
        llm.invoke_with_deadline(model.with_structured_output(dict), [], time.monotonic() + 0.1)
    assert model.calls == []
    assert llm.invoke_with_deadline(model.with_structured_output(dict), [], None) == {"ok": True}


def test_graph_recursion_limit_is_applied(monkeypatch):
    assert llm.GRAPH_RECURSION_LIMIT >= 6  # đường dài nhất của Navigator hiện tại
    monkeypatch.setattr(nav_module, "GRAPH_RECURSION_LIMIT", 2)
    with pytest.raises(AgentError):
        Agent(use_llm=False, dense=False).navigate(message=QUESTION, answers=[], intake=KNOWN, history=[])


# --------------------------------------------------------------------------- Copilot & hỏi đáp sau duyệt

NOW = datetime(2026, 10, 1, tzinfo=UTC)
RECORD = PatientRecord(
    patient_id="p-fault",
    full_name="Hồ sơ giả lập",
    profile=PatientProfile(age=45, gender=Gender.female, genetics_history=["breast_cancer_mother"]),
    reason_for_visit="Tầm soát ung thư vú",
    events=[RecordEvent(id="ev-1", at=NOW, kind="consult.summary", summary="Tư vấn: nữ 45 tuổi, mẹ mắc ung thư vú.")],
)


@pytest.mark.parametrize(
    ("exc", "expected"),
    [
        (_http(openai.NotFoundError, 404), "model_missing"),
        (openai.APITimeoutError(request=_REQ), "timeout"),
        (_schema_error(), "schema_error"),
    ],
)
def test_copilot_brief_and_qa_fall_back(monkeypatch, exc, expected):
    _use(monkeypatch, FakeChatModel(exc))
    copilot = ClinicalCopilot(use_llm=True, dense=False)
    brief = copilot.build_brief(RECORD)
    event = next(e for e in brief.trace_events if e.get("generator"))
    assert event["generator"] == "template_fallback" and event["llm_error_type"] == expected
    assert brief.summary.strip() and brief.draft_plan is not None and SECRET not in brief.model_dump_json()

    answer = copilot.ask("Guideline nhũ ảnh cho phụ nữ 45 tuổi?", RECORD, [])
    assert answer.trace_events[-1]["llm_error_type"] == expected
    assert answer.answer.strip() and SECRET not in answer.model_dump_json()


def test_patient_qa_falls_back_with_label(monkeypatch):
    source = Source(doc_id="breast_uspstf_2024", title="USPSTF", excerpt="Nhũ ảnh mỗi 2 năm.")
    plan = ScreeningPlan(
        items=[PlanItem(cancer_type="breast", method="Nhũ ảnh", interval_months=24, rationale="r", sources=[source])],
        generated_at=NOW,
        model="doctor",
    )
    _use(monkeypatch, FakeChatModel(_http(openai.RateLimitError, 429)))
    result = patient_qa.answer_question("Bao lâu chụp một lần?", plan)
    assert result.insufficient_evidence and result.trace_events[-1]["llm_error_type"] == "rate_limited"
    assert SECRET not in result.model_dump_json()


# --------------------------------------------------------------------------- Chroma (truy xuất dense)


class _BrokenCollection:
    def __init__(self, *, query_result=None, error: Exception | None = None) -> None:
        self.query_result, self.error = query_result, error

    def count(self) -> int:
        return 10

    def query(self, **_kwargs):
        if self.error:
            raise self.error
        return self.query_result


@pytest.mark.parametrize(
    "collection",
    [
        pytest.param(_BrokenCollection(error=RuntimeError(SECRET)), id="query-raises"),
        pytest.param(_BrokenCollection(error=TimeoutError()), id="query-timeout"),
    ],
)
def test_chroma_failure_falls_back_to_bm25(monkeypatch, collection):
    monkeypatch.setattr(retriever, "_collection", lambda _path: collection)
    result = retriever.retrieve("tầm soát ung thư đại trực tràng", dense=True)
    assert result.dense_status == "unavailable" and result.sources


def test_chroma_missing_collection_falls_back_to_bm25(monkeypatch):
    def _missing(_path):
        raise LookupError("collection chưa được ingest")

    monkeypatch.setattr(retriever, "_collection", _missing)
    result = retriever.retrieve("tầm soát ung thư phổi", dense=True)
    assert result.dense_status == "unavailable" and result.sources


def test_chroma_returning_unknown_ids_cannot_inject_sources(monkeypatch):
    collection = _BrokenCollection(query_result={"ids": [["ghost-doc#0", "../../etc/passwd"]]})
    monkeypatch.setattr(retriever, "_collection", lambda _path: collection)
    result = retriever.retrieve("tầm soát ung thư phổi", dense=True)
    known = {c.doc_id for c in retriever.load_chunks()}
    assert result.dense_status == "ok" and result.sources
    assert all(s.doc_id in known for s in result.sources)


def test_copilot_qa_error_event_carries_http_status(monkeypatch):
    """C-7: hỏi đáp Copilot (không qua LangGraph) gắn mã HTTP vào chính event lỗi, không thêm event riêng."""
    _use(monkeypatch, FakeChatModel(_http(openai.RateLimitError, 429)))
    answer = ClinicalCopilot(use_llm=True, dense=False).ask("Guideline nhũ ảnh cho phụ nữ 45 tuổi?", RECORD, [])
    last = answer.trace_events[-1]
    assert last["llm_error_type"] == "rate_limited" and last["llm_error_status"] == 429
    assert last["llm_error_class"] == "RateLimitError"
