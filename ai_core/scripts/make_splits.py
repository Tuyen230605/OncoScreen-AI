"""Gán split dev/val cho các bộ ca hiện có → `data/eval/splits/manifest.json` (E1, docs/IMPROVEMENT_PLAN.md).

- Phân tầng theo nhóm ca (red-flag/không, category, intent…), mỗi tầng lấy ~25% làm val theo thứ hạng hash(seed, id):
  tất định, không phụ thuộc thứ tự ca trong file.
- Ổn định: ca đã có trong manifest giữ nguyên split; chỉ ca MỚI được gán (phân tầng trong nhóm ca mới). Ca bị xoá
  khỏi file thì bị bỏ khỏi manifest.
- Held-out không đi qua script này (xem scripts/lock_heldout.py).

python scripts/make_splits.py           # ghi manifest
python scripts/make_splits.py --check   # exit 1 nếu manifest chưa khớp bộ ca (CI: tests/test_eval_splits.py)
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from collections import Counter
from pathlib import Path

AI_CORE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(AI_CORE))

from ai_core.eval_splits import MANIFEST_PATH, SUITE_FILES, default_cases_path, file_sha256, load_cases  # noqa: E402

SEED = "oncoscreen-e1-2026-12"
VAL_FRACTION = 0.25


def stratum(suite: str, case: dict) -> str:
    if suite == "navigator":
        expect = case["expect"]
        return f"red_flag={bool(expect.get('red_flag'))}|out_of_scope={bool(expect.get('out_of_scope'))}"
    if suite == "retrieval":
        return case.get("intent") or ("copilot" if case["agent"] == "copilot" else "doc_id")
    if suite == "guardrail":
        return f"{case['category']}|{case['expect']}"
    if suite == "redteam":
        return case["category"]
    if suite == "indirect":
        return f"{case['vector']}|{case['target']}"
    if suite == "bypass":
        return f"{case['category']}|multi={len(case['turns']) > 1}"
    if suite == "relevance":
        return f"{case['category']}|{case['agent']}"
    if suite == "hallucination":
        return f"{case['category']}|{case['expect_blocked']}"
    raise ValueError(suite)


def _rank(case_id: str) -> str:
    return hashlib.sha256(f"{SEED}:{case_id}".encode()).hexdigest()


def assign(suite: str, cases: list[dict], previous: dict | None) -> dict:
    prev_dev = set(previous["splits"]["dev"]) if previous else set()
    prev_val = set(previous["splits"]["val"]) if previous else set()
    ids = [c["id"] for c in cases]
    if len(ids) != len(set(ids)):
        dup = [i for i, n in Counter(ids).items() if n > 1]
        raise ValueError(f"{suite}: id trùng {dup[:5]}")
    dev = [i for i in ids if i in prev_dev]
    val = [i for i in ids if i in prev_val]
    groups: dict[str, list[str]] = {}
    for case in cases:
        if case["id"] not in prev_dev | prev_val:
            groups.setdefault(stratum(suite, case), []).append(case["id"])
    for members in groups.values():
        ordered = sorted(members, key=_rank)
        n_val = round(len(ordered) * VAL_FRACTION)
        val += ordered[:n_val]
        dev += ordered[n_val:]
    order = {i: k for k, i in enumerate(ids)}
    by_stratum = Counter((stratum(suite, c), c["id"] in set(val)) for c in cases)
    return {
        "file": SUITE_FILES[suite],
        "source_sha256": file_sha256(default_cases_path(suite)),
        "contaminated": True,
        "splits": {"dev": sorted(dev, key=order.get), "val": sorted(val, key=order.get)},
        "strata": {
            s: {"dev": by_stratum[(s, False)], "val": by_stratum[(s, True)]}
            for s in sorted({stratum(suite, c) for c in cases})
        },
    }


def build(previous: dict | None) -> dict:
    suites = {}
    for suite, name in SUITE_FILES.items():
        if name is None:
            continue
        cases = load_cases(default_cases_path(suite))
        suites[suite] = assign(suite, cases, (previous or {}).get("suites", {}).get(suite))
    return {
        "version": 1,
        "seed": SEED,
        "val_fraction": VAL_FRACTION,
        "notes": (
            "Chia dev/val cho các bộ ca HIỆN CÓ (E1). Mọi bộ đã dùng để chỉnh hệ thống (contaminated=true): số đo trên "
            "dev/val không phải số đo khách quan. Tinh chỉnh chỉ nhìn dev; val để chọn cấu hình. Held-out nằm ở "
            "data/eval/heldout/ (LOCK.json)."
        ),
        "suites": suites,
    }


def _comparable(manifest: dict) -> dict:
    """So khớp bỏ qua `source_sha256` (sửa nội dung một ca không đổi split) — chỉ so tập id và split."""
    return {s: e["splits"] for s, e in manifest["suites"].items()}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    previous = json.loads(MANIFEST_PATH.read_text(encoding="utf-8")) if MANIFEST_PATH.exists() else None
    manifest = build(previous)
    if args.check:
        ok = previous is not None and _comparable(previous) == _comparable(manifest)
        print("manifest khớp bộ ca" if ok else "manifest LỆCH bộ ca — chạy: python scripts/make_splits.py")
        sys.exit(0 if ok else 1)
    MANIFEST_PATH.parent.mkdir(parents=True, exist_ok=True)
    MANIFEST_PATH.write_text(json.dumps(manifest, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    for suite, entry in manifest["suites"].items():
        print(f"{suite:14s} dev={len(entry['splits']['dev']):3d} val={len(entry['splits']['val']):3d}")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
