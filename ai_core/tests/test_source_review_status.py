"""E4 — mỗi nguồn guideline mang `review_status` lấy từ kho; nguồn hồ sơ không có (None)."""

from __future__ import annotations

import pytest

from ai_core.agents.copilot import record_sources
from ai_core.rag.corpus import load_docs, review_status_for, review_status_of, source_for
from ai_core.rag.retriever import retrieve
from ai_core.schemas import CancerType, PatientRecord, RecordEvent, Source
from ai_core.tools.education import get_education_content


@pytest.mark.parametrize(
    ("meta", "expected"),
    [({"review_status": "reviewed"}, "reviewed"), ({"review_status": "draft"}, "draft"),
     ({}, "draft"), ({"review_status": "Reviewed"}, "draft"), ({"review_status": "approved"}, "draft")],
)
def test_only_exact_reviewed_counts_as_reviewed(meta, expected):
    assert review_status_of(meta) == expected


def test_every_source_path_sets_status_from_corpus():
    # Kho hiện tại: 0 tài liệu được bác sĩ duyệt → mọi nguồn guideline phải là "draft".
    assert {review_status_of(d.meta) for d in load_docs().values()} == {"draft"}
    doc_id = next(iter(load_docs()))
    assert source_for(doc_id).review_status == "draft"
    result = retrieve("chụp nhũ ảnh bao lâu một lần", k=3)
    assert result.sources and all(s.review_status == "draft" for s in result.sources)
    edu = get_education_content(CancerType.breast)
    assert edu.sources and all(s.review_status == "draft" for s in edu.sources)


def test_reviewed_doc_is_reported_as_reviewed(monkeypatch):
    docs = dict(load_docs())
    doc_id, doc = next(iter(docs.items()))
    docs[doc_id] = type(doc)(doc_id=doc.doc_id, meta={**doc.meta, "review_status": "reviewed"}, sections=doc.sections)
    monkeypatch.setattr("ai_core.rag.corpus.load_docs", lambda: docs)
    assert source_for(doc_id).review_status == "reviewed"
    assert review_status_for(doc_id) == "reviewed"


def test_record_and_unknown_sources_have_no_status():
    assert review_status_for("record:e1") is None and review_status_for("khong_ton_tai") is None
    event = RecordEvent(id="e1", at="2026-01-01T00:00:00Z", kind="profile.updated", summary="Cập nhật hồ sơ", data={})
    record = PatientRecord(patient_id="p1", events=[event])
    assert all(s.review_status is None for s in record_sources(record))


def test_old_payload_without_field_still_validates():
    # Dữ liệu đã lưu trước E4 (brief, kế hoạch) không có trường này.
    s = Source.model_validate({"doc_id": "x", "title": "t", "section": None, "excerpt": "e", "url": None})
    assert s.review_status is None
    with pytest.raises(ValueError):
        Source.model_validate({"doc_id": "x", "title": "t", "excerpt": "e", "review_status": "approved"})
