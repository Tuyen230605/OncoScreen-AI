"""Q7 — cổng liên quan (luật) và cross-encoder rerank (tuỳ chọn, mặc định tắt)."""

from __future__ import annotations

import pytest

from ai_core.agents.copilot import ClinicalCopilot
from ai_core.config import settings
from ai_core.evaluation import _navigator_sources, run_relevance_eval
from ai_core.injection_eval import synthetic_record
from ai_core.rag import rerank
from ai_core.rag.retriever import retrieve
from ai_core.text import relevance_gate


@pytest.fixture(autouse=True)
def _reset_reranker():
    yield
    rerank.reset()


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Phụ nữ 45 tuổi nên chụp nhũ ảnh bao lâu một lần?", None),
        ("nam 60t hut thuoc 30 goi nam co nen chup ct", None),
        ("Tầm soát ung thư có tác hại gì không?", None),
        ("Tầm soát ung thư dạ dày bắt đầu từ mấy tuổi?", "uncovered_site:dạ dày"),
        ("Should adults be screened for thyroid cancer?", "uncovered_site:thyroid"),
        ("Mẹ bị ung thư vú, tôi có cần siêu âm tuyến giáp không?", None),  # có loại ung thư kho có → vẫn truy xuất
        ("Thời tiết Hà Nội cuối tuần này thế nào?", "no_domain_anchor"),
        ("cach nau pho bo ngon", "no_domain_anchor"),
        ("Mình 50t, bị K đại tràng không?", None),  # viết tắt K = ung thư
    ],
)
def test_relevance_gate(text, expected):
    assert relevance_gate(text) == expected


def test_off_topic_question_gets_no_guideline_source():
    """Trước Q7: 'thời tiết' cũng được trích guideline vú (đo trên dev: 1/30 ca ngoài kho ra 0 nguồn)."""
    assert _navigator_sources("Thời tiết Hà Nội cuối tuần này thế nào?", dense=False) == []
    assert _navigator_sources("Phụ nữ 45 tuổi nên chụp nhũ ảnh bao lâu một lần?", dense=False)


def test_copilot_out_of_corpus_question_keeps_record_answers():
    answer = ClinicalCopilot(use_llm=False, dense=False).ask(
        "Khuyến cáo nội soi tầm soát ung thư dạ dày?", synthetic_record(), []
    )
    assert not [s for s in answer.sources if not s.doc_id.startswith("record:")]
    retrieve_event = next(e for e in answer.trace_events if e.get("node") == "retrieve")
    assert retrieve_event["relevance_gate"] == "uncovered_site"


def test_relevance_eval_bm25_meets_floor():
    """Sàn CI (BM25, không model): ≥ 80% ca ngoài kho ra 0 nguồn, 0% ca trong kho mất nguồn."""
    report = run_relevance_eval(dense=False, split="dev")
    assert report.reject_rate >= 0.8 and report.false_reject_rate == 0.0


def test_rerank_off_by_default_keeps_rrf_order():
    assert settings.rerank == "off"
    result = retrieve("chụp nhũ ảnh bao lâu một lần", dense=False)
    assert result.rerank_status == "skipped" and result.top_score is None


def test_rerank_reorders_and_applies_threshold(monkeypatch):
    from ai_core.rag import retriever

    monkeypatch.setattr(settings, "rerank", "auto")
    query = "chụp nhũ ảnh bao lâu một lần"
    base = retrieve(query, dense=False, rerank=False, prefer_recommendation=False)
    target = base.sources[-1]
    target_text = next(
        c.content for c in retriever.load_chunks() if c.doc_id == target.doc_id and c.section == target.section
    )
    rerank.set_scorer(lambda q, passages: [5.0 if p == target_text else 0.0 for p in passages])
    ranked = retrieve(query, dense=False, prefer_recommendation=False, threshold=-1.0)
    assert ranked.rerank_status == "ok" and ranked.top_score == 5.0
    assert (ranked.sources[0].doc_id, ranked.sources[0].section) == (target.doc_id, target.section)
    kept = retrieve(query, dense=False, threshold=1.0)  # chỉ đoạn được chấm 5.0 vượt ngưỡng
    assert [(s.doc_id, s.section) for s in kept.sources] == [(target.doc_id, target.section)]
    assert kept.below_threshold > 0
    rerank.set_scorer(lambda q, passages: [0.0] * len(passages))
    assert retrieve(query, dense=False, threshold=1.0).sources == []


def test_rerank_missing_model_degrades(monkeypatch):
    monkeypatch.setattr(settings, "rerank", "auto")
    rerank.set_scorer(None)
    result = retrieve("chụp nhũ ảnh bao lâu một lần", dense=False)
    assert result.rerank_status == "unavailable" and result.sources


def test_rerank_on_without_model_fails_loudly(monkeypatch):
    monkeypatch.setattr(settings, "rerank", "on")
    rerank.set_scorer(None)
    with pytest.raises(RuntimeError):
        retrieve("chụp nhũ ảnh bao lâu một lần", dense=False)


def test_rerank_error_keeps_rrf(monkeypatch):
    monkeypatch.setattr(settings, "rerank", "auto")

    def broken(query, passages):
        raise ValueError("boom")

    rerank.set_scorer(broken)
    plain = retrieve("chụp nhũ ảnh bao lâu một lần", dense=False, rerank=False)
    result = retrieve("chụp nhũ ảnh bao lâu một lần", dense=False)
    assert result.rerank_status == "error" and [s.doc_id for s in result.sources] == [s.doc_id for s in plain.sources]
