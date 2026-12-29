"""V0: phiên bản prompt / luật / red-flag / kho / index là hash nội dung (docs/IMPROVEMENT_PLAN.md)."""

import json

from ai_core import prompts, versions


def test_every_prompt_is_versioned_including_intake_extraction():
    names = versions.prompt_versions()
    assert {"NAVIGATOR_SYSTEM_PROMPT", "COPILOT_SYSTEM_PROMPT", "INTAKE_EXTRACT_SYSTEM_PROMPT"} <= set(names)
    assert all(len(v) == 10 for v in names.values())


def test_prompt_version_changes_when_a_prompt_changes(monkeypatch):
    before = versions.prompt_version()
    monkeypatch.setattr(prompts, "NAVIGATOR_SYSTEM_PROMPT", prompts.NAVIGATOR_SYSTEM_PROMPT + " ")
    assert versions.prompt_version() != before


def test_rules_version_has_declared_number_and_content_hash(tmp_path):
    path = tmp_path / "rules.json"
    path.write_text(json.dumps({"version": "0.4", "rules": []}), encoding="utf-8")
    v1 = versions.rules_version(path)
    path.write_text(json.dumps({"version": "0.4", "rules": [{"id": "x"}]}), encoding="utf-8")
    v2 = versions.rules_version(path)
    assert v1.startswith("0.4+") and v2.startswith("0.4+") and v1 != v2  # quên tăng số vẫn bị phát hiện


def test_corpus_version_ignores_line_endings_and_tracks_content(tmp_path):
    (tmp_path / "a.md").write_bytes(b"---\nx: 1\n---\n## A\nnoi dung\n")
    lf = versions.corpus_version(tmp_path)
    (tmp_path / "a.md").write_bytes(b"---\r\nx: 1\r\n---\r\n## A\r\nnoi dung\r\n")
    assert versions.corpus_version(tmp_path) == lf
    (tmp_path / "b.md").write_text("## B\n", encoding="utf-8")
    assert versions.corpus_version(tmp_path) != lf


def test_index_manifest_detects_stale_index(tmp_path):
    store, docs = tmp_path / "store", tmp_path / "docs"
    docs.mkdir()
    (docs / "a.md").write_text("## A\n", encoding="utf-8")
    assert versions.index_stale(store, docs) is None  # chưa ingest → agent chạy BM25
    manifest = versions.write_index_manifest(store, chunk_count=1, guidelines_dir=docs)
    assert versions.read_index_manifest(store)["index_version"] == manifest["index_version"]
    assert versions.index_stale(store, docs) is False
    (docs / "a.md").write_text("## A sửa\n", encoding="utf-8")
    assert versions.index_stale(store, docs) is True  # sửa guideline mà quên ingest lại


def test_snapshot_has_all_fields():
    versions.versions.cache_clear()
    snap = versions.versions()
    assert set(snap) == {
        "prompt_version", "rules_version", "red_flags_version", "red_flag_semantic_version",
        "care_guide_version", "corpus_version", "kb_version", "index_version", "index_stale",
    }
    assert snap["rules_version"].startswith("0.5+")
