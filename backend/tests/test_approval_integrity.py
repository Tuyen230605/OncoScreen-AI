"""H1 — toàn vẹn phê duyệt (approval_hash) và số đo automation bias (chỉ đo, không chặn bác sĩ)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from app.database import SessionLocal
from app.models import AuditLog, Encounter
from app.services import encounter_service
from tests.conftest import API
from tests.test_journey import _started_encounter


def _finalize(client, doctor, enc, **body):
    r = client.post(
        f"{API}/doctor/encounters/{enc['id']}/finalize", json={"conclusion": "ok", **body}, headers=doctor
    )
    assert r.status_code == 200, r.text
    return r.json()


def test_finalize_stores_hash_and_reports_ok(client, doctor):
    patient, _, enc = _started_encounter(client, doctor)
    assert enc["integrity"] == "none"  # chưa kết thúc khám
    out = _finalize(client, doctor, enc)
    assert out["integrity"] == "ok" and out["review_seconds"] is not None
    with SessionLocal() as db:
        e = db.get(Encounter, enc["id"])
        assert e.approval_hash and len(e.approval_hash) == 64 and e.plan_edited is False
        audit = db.query(AuditLog).filter_by(action="encounter.finalize").one()
        assert audit.after["approval_hash"] == e.approval_hash
    seen = client.get(f"{API}/encounters/{enc['id']}", headers=patient).json()
    assert seen["integrity"] == "ok" and seen["review_seconds"] is None  # bệnh nhân không thấy số đo duyệt


def test_direct_db_edit_is_detected(client, doctor):
    """Sửa kế hoạch đã duyệt thẳng trong DB → bác sĩ thấy integrity=mismatch + cảnh báo; bệnh nhân bị chặn (409)."""
    patient, _, enc = _started_encounter(client, doctor)
    _finalize(client, doctor, enc)
    with SessionLocal() as db:
        e = db.get(Encounter, enc["id"])
        plan = dict(e.final_plan)
        plan["items"] = [{**plan["items"][0], "interval_months": 120}, *plan["items"][1:]]
        e.final_plan = plan
        db.commit()
    assert client.get(f"{API}/doctor/encounters/{enc['id']}", headers=doctor).json()["integrity"] == "mismatch"
    assert client.get(f"{API}/encounters/{enc['id']}", headers=patient).status_code == 409
    metrics = client.get(f"{API}/doctor/metrics", headers=doctor).json()
    assert metrics["approval_integrity_mismatches"] == 1
    assert any(a["code"] == "approval_integrity_mismatch" and a["severity"] == "critical" for a in metrics["alerts"])


def test_conclusion_edit_is_detected_too(client, doctor):
    _, _, enc = _started_encounter(client, doctor)
    _finalize(client, doctor, enc)
    with SessionLocal() as db:
        e = db.get(Encounter, enc["id"])
        e.conclusion = "kết luận khác"
        db.commit()
        assert encounter_service.integrity(db.get(Encounter, enc["id"])) == "mismatch"


def test_patient_is_blocked_when_only_fields_outside_plan_were_edited(client, doctor):
    """Ghi chú lâm sàng không nằm trong approval_sha256 (audit) nhưng có trong approval_hash → vẫn phải chặn."""
    patient, _, enc = _started_encounter(client, doctor)
    _finalize(client, doctor, enc, clinical_notes="ghi chú gốc")
    with SessionLocal() as db:
        db.get(Encounter, enc["id"]).clinical_notes = "đã bị sửa"
        db.commit()
    assert client.get(f"{API}/encounters/{enc['id']}", headers=patient).status_code == 409


def test_legacy_encounter_without_hash_is_none(client, doctor):
    _, _, enc = _started_encounter(client, doctor)
    _finalize(client, doctor, enc)
    with SessionLocal() as db:
        e = db.get(Encounter, enc["id"])
        e.approval_hash = None
        db.commit()
        assert encounter_service.integrity(db.get(Encounter, enc["id"])) == "none"


def test_automation_bias_metrics(client, doctor):
    # Ca 1: duyệt nguyên bản nháp, nhanh (< 30 s) → "duyệt nhanh không sửa"
    _, _, fast = _started_encounter(client, doctor, email="fast@test.vn")
    _finalize(client, doctor, fast)
    # Ca 2: sửa kế hoạch, brief hiển thị từ 10 phút trước
    _, _, slow = _started_encounter(client, doctor, email="slow@test.vn")
    with SessionLocal() as db:
        e = db.get(Encounter, slow["id"])
        e.brief_shown_at = datetime.now(UTC) - timedelta(minutes=10)
        db.commit()
    plan = slow["draft_plan"]
    plan["items"] = plan["items"][:1]
    _finalize(client, doctor, slow, final_plan=plan)
    m = client.get(f"{API}/doctor/metrics", headers=doctor).json()
    assert m["approved_unedited_rate"] == 0.5 and m["fast_unedited_rate"] == 0.5
    assert m["review_seconds_p50"] >= 0
    [row] = m["review_by_doctor"]
    assert row["finalized"] == 2 and row["fast_unedited_rate"] == 0.5
    with SessionLocal() as db:
        assert db.get(Encounter, slow["id"]).review_seconds >= 600


def test_source_review_status_comes_from_corpus_not_client(client, doctor):
    """E4: client gửi `review_status: reviewed` cho nguồn → backend đặt lại theo kho (hiện mọi guideline là draft)."""
    _, _, enc = _started_encounter(client, doctor)
    plan = enc["draft_plan"]
    assert plan and all(s["review_status"] == "draft" for it in plan["items"] for s in it["sources"])
    for it in plan["items"]:
        for s in it["sources"]:
            s["review_status"] = "reviewed"
    out = _finalize(client, doctor, enc, final_plan=plan)
    assert all(s["review_status"] == "draft" for it in out["final_plan"]["items"] for s in it["sources"])
    with SessionLocal() as db:
        assert db.get(Encounter, enc["id"]).plan_edited is False  # chỉ đổi metadata, không phải nội dung


def test_draft_saved_before_review_status_is_not_counted_as_edited(client, doctor):
    _, _, enc = _started_encounter(client, doctor)
    with SessionLocal() as db:  # bản nháp lưu trước E4: nguồn không có khoá review_status
        e = db.get(Encounter, enc["id"])
        legacy = {**e.draft_plan, "items": [
            {**it, "sources": [{k: v for k, v in s.items() if k != "review_status"} for s in it["sources"]]}
            for it in e.draft_plan["items"]
        ]}
        e.draft_plan = legacy
        db.commit()
    _finalize(client, doctor, enc)
    with SessionLocal() as db:
        assert db.get(Encounter, enc["id"]).plan_edited is False
