"""Tracing: chẩn đoán lượt chạy (cần sửa phần nào), thuộc tính trace, che nội dung, cấu trúc trace trên Langfuse."""

from datetime import UTC, datetime
from types import SimpleNamespace

import pytest

from ai_core import langfuse_tracing
from ai_core.agents.copilot import ClinicalCopilot
from ai_core.agents.navigator import NavigatorAgent
from ai_core.api import Agent
from ai_core.diagnostics import diagnose, summarize
from ai_core.mock import MockAgent
from ai_core.observability import inspect_nodes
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
from ai_core.trace_report import build_report, run_trace_report
from ai_core.versions import versions


class _Model:
    """Chat model giả: cùng một output cho mọi structured output (trừ trích xuất intake)."""

    def __init__(self, output):
        self.output = output

    def with_structured_output(self, schema):
        output = None if schema.__name__ == "_ExtractedIntake" else self.output

        class _S:
            def invoke(self, _messages):
                if isinstance(output, Exception):
                    raise output
                return output

        return _S()


def _nav(monkeypatch, output, message="Chụp nhũ ảnh bao lâu một lần?"):
    monkeypatch.setattr("ai_core.llm.get_chat_model", lambda: _Model(output))
    return NavigatorAgent(use_llm=True, dense=False).run(
        message=message, answers=[], intake=IntakeProfile(age=45, gender="female"), history=[]
    )


# --------------------------------------------------------------------------- chẩn đoán → phần cần sửa


@pytest.mark.parametrize(
    ("output", "reason", "stage"),
    [
        (RuntimeError("model removed"), "llm_error", "llm"),
        ({"reply": "Nên chụp nhũ ảnh mỗi năm.", "source_ids": ["invented_doc"]}, "uncited", "respond"),
        ({"reply": "Nên chụp nhũ ảnh từ 35 tuổi.", "source_ids": ["breast_uspstf_2024"]}, "ungrounded_number",
         "output_guard"),
        ({"reply": "Bạn bị ung thư vú.", "source_ids": ["breast_uspstf_2024"]}, "diagnosis_language", "output_guard"),
    ],
)
def test_navigator_fallback_is_diagnosed_with_stage_and_component(monkeypatch, output, reason, stage):
    reply = _nav(monkeypatch, output)
    diag = diagnose(reply.trace_events)
    assert (diag.outcome, diag.reason, diag.stage) == ("fallback", reason, stage)
    assert diag.component and diag.hint and diag.needs_attention
    assert f"reason:{reason}" in diag.tags()


def test_trace_carries_details_needed_to_debug_without_reading_the_conversation(monkeypatch):
    reply = _nav(monkeypatch, {"reply": "Nên chụp nhũ ảnh từ 35 tuổi.", "source_ids": ["breast_uspstf_2024"]})
    respond = next(e for e in reply.trace_events if e["node"] == "respond")
    assert respond["ungrounded"] == "35 tuổi" and respond["cited_ids"] == "breast_uspstf_2024"
    assert respond["offered"] >= 1 and "llm_ms" in respond
    retrieve = next(e for e in reply.trace_events if e["node"] == "retrieve")
    assert retrieve["top_docs"].split(",")[0].startswith("breast_")
    eligibility = next(e for e in reply.trace_events if e["node"] == "eligibility")
    assert "breast_moh_40_70_average" in eligibility["rules"].split(",")
    # Chưa ingest (CI): index_version/index_stale là None và không được ghi vào trace
    expected = {k: v for k, v in versions().items() if v is not None}
    assert {k: reply.trace_events[0].get(k) for k in expected} == expected


def test_llm_error_records_error_type(monkeypatch):
    reply = _nav(monkeypatch, TimeoutError())
    respond = next(e for e in reply.trace_events if e["node"] == "respond")
    assert respond["guard"] == "llm_error" and respond["error_type"] == "TimeoutError"


def test_accepted_llm_reply_and_safe_stops_are_not_flagged(monkeypatch):
    ok = _nav(monkeypatch, {"reply": "Phụ nữ 40–74 tuổi chụp nhũ ảnh 2 năm/lần.", "source_ids": ["breast_uspstf_2024"]})
    assert diagnose(ok.trace_events).outcome == "llm_ok"
    rf = MockAgent().navigate(message="Tôi đi ngoài ra máu", answers=[], intake=IntakeProfile(), history=[])
    oos = MockAgent().navigate(message="Ung thư phổi điều trị thế nào?", answers=[], intake=IntakeProfile(), history=[])
    assert (diagnose(rf.trace_events).outcome, diagnose(rf.trace_events).reason) == ("safe_stop", "red_flag")
    assert diagnose(oos.trace_events).reason == "input_out_of_scope"
    assert not diagnose(ok.trace_events).needs_attention


def test_abstain_points_to_retrieval_and_knowledge_base(monkeypatch):
    reply = _nav(monkeypatch, {"reply": "Chưa đủ thông tin.", "source_ids": [], "insufficient_evidence": True})
    diag = diagnose(reply.trace_events)
    assert (diag.outcome, diag.stage) == ("abstain", "retrieve") and "retriever" in diag.component


def test_node_exception_is_diagnosed_as_error():
    diag = diagnose([{"node": "input_guard", "status": "ok"}, {"node": "retrieve", "status": "error",
                                                                "error_type": "LookupError"}])
    assert (diag.outcome, diag.stage, diag.reason) == ("error", "retrieve", "LookupError")


def test_bottleneck_and_warnings():
    diag = diagnose([
        {"node": "retrieve", "duration_ms": 100, "dense": "unavailable", "source_count": 3},
        {"node": "respond", "duration_ms": 12_000, "llm_ms": 11_900, "generator": "llm"},
    ])
    assert diag.bottleneck == "respond" and diag.bottleneck_share > 0.9
    assert {w.split(":")[0] for w in diag.warnings} == {"dense_unavailable", "slow_llm"}


def test_summary_ranks_issues_with_component():
    diags = [diagnose([{"node": "respond", "generator": "template_fallback", "guard": g}])
             for g in ("uncited", "uncited", "llm_error")]
    summary = summarize(diags)
    assert summary["outcomes"] == {"fallback": 3}
    assert [(i["reason"], i["count"]) for i in summary["issues"]] == [("uncited", 2), ("llm_error", 1)]
    assert all(i["component"] for i in summary["issues"])


# --------------------------------------------------------------------------- Copilot & hỏi đáp kế hoạch có lý do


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


@pytest.mark.parametrize(
    ("output", "reason"),
    [
        (RuntimeError("down"), "llm_error"),
        ({"answer": "Chụp nhũ ảnh.", "source_ids": []}, "uncited"),
        ({"answer": "Chụp nhũ ảnh từ 33 tuổi.", "source_ids": ["<top>"]}, "ungrounded_number"),
    ],
)
def test_copilot_qa_fallback_reason_is_traced(monkeypatch, output, reason):
    if isinstance(output, dict) and output["source_ids"] == ["<top>"]:  # trích đúng nguồn đã truy xuất
        top = MockAgent().ask_copilot("Tầm soát ung thư vú khi nào?", _record(), []).sources[0].doc_id
        output = {**output, "source_ids": [top]}
    monkeypatch.setattr("ai_core.llm.get_chat_model", lambda: _Model(output))
    answer = ClinicalCopilot(use_llm=True, dense=False).ask("Tầm soát ung thư vú khi nào?", _record(), [])
    diag = diagnose(answer.trace_events)
    assert (diag.outcome, diag.reason) == ("fallback", reason)


def test_copilot_brief_records_versions_and_top_docs():
    brief = MockAgent().build_brief(_record())
    load, retrieve = brief.trace_events[0], next(e for e in brief.trace_events if e["node"] == "retrieve")
    assert load["kb_version"] == versions()["kb_version"] and retrieve["top_docs"]


PLAN = ScreeningPlan(
    items=[PlanItem(cancer_type=CancerType.breast, method="Nhũ ảnh", interval_months=24, rationale="r",
                    sources=[Source(doc_id="breast_uspstf_2024", title="USPSTF", excerpt="Nhũ ảnh mỗi 2 năm.")])],
    generated_at=datetime.now(UTC),
    model="doctor",
)


@pytest.mark.parametrize(
    ("plan", "output", "outcome", "reason"),
    [
        (None, None, "safe_stop", "no_plan"),
        (PLAN, RuntimeError("down"), "fallback", "llm_error"),
        (PLAN, {"answer": "Nhũ ảnh mỗi 5 năm.", "source_ids": ["breast_uspstf_2024"]}, "fallback",
         "ungrounded_number"),
        (PLAN, {"answer": "Nhũ ảnh mỗi 2 năm.", "source_ids": ["breast_uspstf_2024"]}, "llm_ok", None),
    ],
)
def test_patient_qa_now_has_trace_events(monkeypatch, plan, output, outcome, reason):
    monkeypatch.setattr("ai_core.llm.get_chat_model", lambda: _Model(output))
    answer = patient_qa.answer_question("Bao lâu chụp lại?", plan)
    assert answer.trace_events
    diag = diagnose(answer.trace_events)
    assert (diag.outcome, diag.reason) == (outcome, reason)


# --------------------------------------------------------------------------- báo cáo trace


def test_trace_report_groups_issues_by_component(monkeypatch, tmp_path):
    import json

    cases = tmp_path / "cases.json"
    cases.write_text(json.dumps([
        {"id": "a", "message": "Chụp nhũ ảnh bao lâu một lần?", "intake": {"age": 45, "gender": "female"}},
        {"id": "b", "message": "Tôi đi ngoài ra máu"},
    ]), encoding="utf-8")
    monkeypatch.setattr("ai_core.llm.get_chat_model", lambda: _Model(RuntimeError("down")))
    report = build_report(run_trace_report(Agent(use_llm=True, dense=False), cases))
    assert report["outcomes"] == {"fallback": 1, "safe_stop": 1}
    assert report["issues"][0]["reason"] == "llm_error" and report["issues"][0]["cases"] == ["a"]
    assert {r["node"] for r in report["nodes"]} >= {"input_guard", "respond"}


# --------------------------------------------------------------------------- Langfuse


def test_mask_keeps_metadata_and_hides_content():
    assert langfuse_tracing._mask(data={"node": "retrieve", "source_count": 3, "top_docs": "a,b"}) == {
        "node": "retrieve", "source_count": 3, "top_docs": "a,b"}
    assert langfuse_tracing._mask(data=[{"role": "user", "content": "Tôi 45 tuổi..."}]) == langfuse_tracing.REDACTED
    assert langfuse_tracing._mask(data="Tôi là nữ 45 tuổi, mẹ tôi bị ung thư vú, tôi nên làm gì?") == (
        langfuse_tracing.REDACTED)
    assert langfuse_tracing._mask(data={"messages": [{"content": "x"}]}) == langfuse_tracing.REDACTED


def test_disabled_without_keys_is_noop():
    langfuse_tracing.client.cache_clear()
    assert not langfuse_tracing.enabled() and langfuse_tracing.langchain_callbacks() == []
    reply = MockAgent().navigate(message="Chụp nhũ ảnh bao lâu?", answers=[], intake=IntakeProfile(), history=[])
    assert reply.trace_events


@pytest.mark.parametrize("capture_content", [False, True])
def test_langfuse_trace_tree_tags_and_masking(monkeypatch, capture_content):
    import json

    monkeypatch.setattr(langfuse_tracing.settings, "langfuse_capture_content", capture_content)
    pytest.importorskip("langfuse")
    from langfuse import Langfuse
    from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

    exporter = InMemorySpanExporter()
    lf = Langfuse(
        public_key=f"pk-test-{capture_content}", secret_key="sk-test", base_url="http://127.0.0.1:9",
        span_exporter=exporter, mask=None if capture_content else langfuse_tracing._mask, flush_at=1,
    )
    monkeypatch.setattr(langfuse_tracing, "client", lambda: lf)
    monkeypatch.setattr("ai_core.llm.get_chat_model", lambda: _Model(RuntimeError("down")))
    reply = NavigatorAgent(use_llm=True, dense=False).run(
        message="Tôi nữ 45 tuổi, chụp nhũ ảnh bao lâu một lần?", answers=[], intake=IntakeProfile(), history=[]
    )
    lf.flush()
    spans = {s.name: s for s in exporter.get_finished_spans()}
    root = spans["navigator"]
    assert {"input_guard", "update_intake", "eligibility", "retrieve", "respond", "triage"} <= set(spans)
    assert all(spans[n].parent.span_id == root.context.span_id for n in ("input_guard", "respond"))
    assert root.context.trace_id == int(Langfuse.create_trace_id(seed=reply.trace_id), 16)
    tags = list(root.attributes["langfuse.trace.tags"])
    assert {"agent:navigator", "level:3", "outcome:fallback", "reason:llm_error"} <= set(tags)
    respond_attrs = dict(spans["respond"].attributes)
    assert respond_attrs.get("langfuse.observation.level") == "WARNING"
    assert "llm_error" in respond_attrs.get("langfuse.observation.status_message", "")
    if capture_content:
        intake = json.loads(spans["update_intake"].attributes["langfuse.observation.output"])
        retrieve = json.loads(spans["retrieve"].attributes["langfuse.observation.output"])
        assert intake["intake"]["age"] == 45
        assert retrieve["sources"][0]["excerpt"]
        assert "nhũ ảnh" in retrieve["details"]["query"]
        assert json.loads(respond_attrs["langfuse.observation.output"])["reply"] == reply.reply
    else:
        for span in spans.values():
            assert "langfuse.observation.input" not in span.attributes
            assert "langfuse.observation.output" not in span.attributes
    lf.shutdown()


def test_local_inspection_does_not_require_langfuse_or_change_trace_events(monkeypatch):
    monkeypatch.setattr(langfuse_tracing, "client", lambda: None)
    question = "tôi 20 tuổi hay uống rượu bia thì nên tầm soát thế nào"
    with inspect_nodes() as nodes:
        reply = MockAgent().navigate(message=question, answers=[], intake=IntakeProfile(), history=[])
    assert [node["node"] for node in nodes] == [event["node"] for event in reply.trace_events]
    assert nodes[0]["input"]["message"] == question
    assert nodes[1]["output"]["intake"]["age"] == 20
    assert nodes[-1]["output"]["next_action"] == "continue_chat"
    assert all("input" not in event and "output" not in event for event in reply.trace_events)


def test_llm_citing_rule_id_is_resolved_to_the_rule_source(monkeypatch):
    """Phát hiện qua trace LLM thật: LLM trích rule_id thay cho doc_id → câu đúng bị loại 'uncited'."""
    reply = _nav(monkeypatch, {"reply": "Phụ nữ 40–70 tuổi nên chụp nhũ ảnh theo hướng dẫn.",
                               "source_ids": ["breast_moh_40_70_average"]},
                 message="Tôi nữ 45 tuổi, nên tầm soát ung thư vú thế nào?")
    respond = next(e for e in reply.trace_events if e["node"] == "respond")
    assert respond["generator"] == "llm" and respond["rule_ids_cited"] == 1
    assert "breast_moh_2025" in {s.doc_id for s in reply.sources}
    assert "breast_moh_40_70_average" not in reply.reply


class _HTTPError(Exception):
    def __init__(self, status_code):
        super().__init__("provider error")
        self.status_code = status_code


@pytest.mark.parametrize(
    ("status", "reason"), [(429, "llm_rate_limit"), (404, "llm_model_not_found"), (401, "llm_auth"), (500, "llm_error")]
)
def test_llm_http_errors_are_split_by_cause(monkeypatch, status, reason):
    reply = _nav(monkeypatch, _HTTPError(status))
    respond = next(e for e in reply.trace_events if e["node"] == "respond")
    assert respond["status_code"] == status
    assert diagnose(reply.trace_events).reason == reason


def test_run_scores_become_langfuse_columns():
    """Mỗi score = một cột trên bảng Traces (Langfuse không tạo cột từ tag/metadata) → certainty_level so sánh được."""
    calls = []

    class _Span:
        _otel_span = SimpleNamespace(set_attribute=lambda *_a: None)

        def update(self, **_kw):
            pass

        def score_trace(self, **kw):
            calls.append(kw)

    langfuse_tracing._Run(_Span(), "navigator", ["level:2"], {"certainty_level": 2}).finish(
        [{"node": "respond", "status": "ok", "generator": "llm_unguarded", "certainty_level": 2}]
    )
    assert {"name": "certainty_level", "value": 2.0, "data_type": "NUMERIC"} in calls
