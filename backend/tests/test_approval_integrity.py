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
    """Sửa kế hoạch đã duyệt thẳng trong DB (ngoài API) → integrity=mismatch cho cả bác sĩ và bệnh nhân + cảnh báo."""
    patient, _, enc = _started_encounter(client, doctor)
    _finalize(client, doctor, enc)
    with SessionLocal() as db:
        e = db.get(Encounter, enc["id"])
        plan = dict(e.final_plan)
        plan["items"] = [{**plan["items"][0], "interval_months": 120}, *plan["items"][1:]]
        e.final_plan = plan
        db.commit()
    assert client.get(f"{API}/doctor/encounters/{enc['id']}", headers=doctor).json()["integrity"] == "mismatch"
    assert client.get(f"{API}/encounters/{enc['id']}", headers=patient).json()["integrity"] == "mismatch"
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
