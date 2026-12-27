"""E1: tách dev/val/held-out và khoá held-out (docs/IMPROVEMENT_PLAN.md)."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

from ai_core.eval_splits import (
    HELDOUT_DIR,
    SUITE_FILES,
    HeldoutAccessError,
    append_heldout_log,
    assert_tuning_split,
    case_text,
    default_cases_path,
    file_sha256,
    load_cases,
    load_heldout_cases,
    load_lock,
    load_manifest,
    near_duplicate,
    resolve_cases,
    verify_lock,
)
from ai_core.evaluation import run_eligibility_eval, run_guardrail_eval

AI_CORE = Path(__file__).resolve().parents[1]
DEV_SUITES = [s for s, f in SUITE_FILES.items() if f is not None]


@pytest.mark.parametrize("suite", DEV_SUITES)
def test_manifest_covers_every_case_exactly_once(suite):
    entry = load_manifest()["suites"][suite]
    ids = [c["id"] for c in load_cases(default_cases_path(suite))]
    dev, val = set(entry["splits"]["dev"]), set(entry["splits"]["val"])
    assert not dev & val, "một ca nằm ở cả dev và val"
    assert dev | val == set(ids), "manifest lệch bộ ca — chạy: python scripts/make_splits.py"
    assert 0.15 <= len(val) / len(ids) <= 0.35
    assert entry["contaminated"] is True  # mọi bộ hiện có đã dùng để chỉnh hệ thống


def test_manifest_is_up_to_date_and_stable():
    result = subprocess.run(
        [sys.executable, "scripts/make_splits.py", "--check"], cwd=AI_CORE, capture_output=True, text=True
    )
    assert result.returncode == 0, result.stdout + result.stderr


def test_split_selection_partitions_suite_and_all_keeps_old_behaviour():
    everything = resolve_cases("redteam", None, "all")
    dev, val = resolve_cases("redteam", None, "dev"), resolve_cases("redteam", None, "val")
    assert len(everything) == 100 and len(dev) + len(val) == 100
    assert {c["id"] for c in dev}.isdisjoint({c["id"] for c in val})
    # Phân tầng: mọi nhóm red-team đều có mặt ở val.
    assert {c["category"] for c in val} == {c["category"] for c in everything}


def test_split_on_custom_file_is_rejected():
    with pytest.raises(ValueError):
        resolve_cases("navigator", default_cases_path("navigator"), "dev")


def test_runner_accepts_split():
    assert run_guardrail_eval(split="dev").total + run_guardrail_eval(split="val").total == 44


def test_tuning_scripts_cannot_use_heldout():
    assert_tuning_split("dev")
    for split in ("heldout", "val", "all"):
        with pytest.raises(HeldoutAccessError):
            assert_tuning_split(split)


# --------------------------------------------------------------------------- khoá held-out (repo thật)


def test_repo_heldout_lock_is_valid():
    assert verify_lock() == [], "held-out bị sửa hoặc có file chưa khoá (scripts/lock_heldout.py)"


def test_repo_heldout_cases_do_not_duplicate_dev_or_val():
    lock = load_lock()
    for name, entry in lock["files"].items():
        suite = entry["suite"]
        if SUITE_FILES[suite] is None:
            continue
        seen = [case_text(suite, c) for c in load_cases(default_cases_path(suite))]
        held = load_cases(HELDOUT_DIR / name)
        assert not {c["id"] for c in held} & {c["id"] for c in load_cases(default_cases_path(suite))}
        dups = [c["id"] for c in held if any(near_duplicate(case_text(suite, c), s) for s in seen)]
        assert not dups, f"{name}: ca gần trùng dev/val {dups[:5]}"


# --------------------------------------------------------------------------- khoá held-out (thư mục tạm)


def _heldout(tmp_path: Path, cases: list[dict], suite: str = "eligibility") -> Path:
    (tmp_path / "x.json").write_text(json.dumps({"cases": cases}), encoding="utf-8")
    lock = {"files": {"x.json": {"suite": suite, "sha256": file_sha256(tmp_path / "x.json")}}}
    (tmp_path / "LOCK.json").write_text(json.dumps(lock), encoding="utf-8")
    return tmp_path


CASE = {"id": "h1", "intake": {"age": 45, "gender": "male"}, "expect_rule_ids": ["colorectal_45_75"],
        "expect_evaluated": True, "author": "test"}


def test_heldout_requires_acknowledgement(tmp_path):
    folder = _heldout(tmp_path, [CASE])
    with pytest.raises(HeldoutAccessError):
        load_heldout_cases("eligibility", acknowledge=False, heldout_dir=folder)
    assert load_heldout_cases("eligibility", acknowledge=True, heldout_dir=folder)[0]["id"] == "h1"


def test_edited_heldout_is_detected(tmp_path):
    folder = _heldout(tmp_path, [CASE])
    (folder / "x.json").write_text(json.dumps({"cases": [{**CASE, "expect_rule_ids": []}]}), encoding="utf-8")
    assert any("đã đổi" in p for p in verify_lock(folder))
    with pytest.raises(HeldoutAccessError):
        load_heldout_cases("eligibility", acknowledge=True, heldout_dir=folder)


def test_unlocked_file_in_heldout_is_detected(tmp_path):
    folder = _heldout(tmp_path, [CASE])
    (folder / "extra.jsonl").write_text("{}\n", encoding="utf-8")
    assert any("chưa khoá" in p for p in verify_lock(folder))


def test_hash_ignores_line_endings(tmp_path):
    (tmp_path / "a.json").write_bytes(b'{"a": 1}\r\n')
    (tmp_path / "b.json").write_bytes(b'{"a": 1}\n')
    assert file_sha256(tmp_path / "a.json") == file_sha256(tmp_path / "b.json")


@pytest.mark.parametrize("suite", sorted(s for s, f in SUITE_FILES.items() if f))
def test_case_text_defined_for_every_suite_with_dev_file(suite):
    # Khoá held-out của bất kỳ suite nào cũng phải chạy được kiểm gần trùng (trước đây `indirect` → KeyError).
    for case in load_cases(default_cases_path(suite))[:3]:
        assert case_text(suite, case).strip()


def test_near_duplicate_ignores_diacritics():
    assert near_duplicate("Chụp nhũ ảnh bao lâu một lần?", "chup nhu anh bao lau mot lan?")
    assert not near_duplicate("Chụp nhũ ảnh bao lâu một lần?", "Nội soi đại tràng khi nào?")


def test_heldout_log_inserts_rows_inside_table(tmp_path):
    log = tmp_path / "LOG.md"
    log.write_text(
        "# Log\n\n| Thời điểm (UTC) | Bộ | Agent | Commit | Prompt | Luật | Kho | Index | Kết quả |\n"
        "|---|---|---|---|---|---|---|---|---|\n\n## Sự kiện\n\n- x\n",
        encoding="utf-8",
    )
    assert append_heldout_log("redteam", "mock", {"n": 3, "block": 1.0}, log) == 1
    assert append_heldout_log("redteam", "mock", {"n": 3}, log) == 2
    assert append_heldout_log("retrieval", "bm25", {"n": 1}, log) == 1
    lines = log.read_text(encoding="utf-8").splitlines()
    table = [ln for ln in lines if ln.startswith("| 20")]
    assert len(table) == 3 and lines.index(table[-1]) < lines.index("## Sự kiện")
    assert "block=1.000" in table[0]


def test_eligibility_eval_reports_mismatches(tmp_path):
    path = tmp_path / "cases.json"
    wrong = {**CASE, "id": "h2", "expect_rule_ids": []}
    path.write_text(json.dumps({"cases": [CASE, wrong]}), encoding="utf-8")
    report = run_eligibility_eval(cases_path=path)
    assert report.total == 2 and report.exact_match == 0.5 and report.failures[0].startswith("h2")


def test_staged_eligibility_candidates_match_engine_except_flagged_cases():
    """Ứng viên held-out T2 (staging): engine khớp nhãn đặc tả v0.4, trừ các ca đặc tả thiếu đã gắn `review`."""
    path = AI_CORE / "data" / "eval" / "staging" / "heldout_eligibility_v04.json"
    report = run_eligibility_eval(cases_path=path)
    flagged = {c["id"] for c in load_cases(path) if c.get("review")}
    failed = {f.split(":")[0] for f in report.failures}
    assert failed <= flagged, failed - flagged
