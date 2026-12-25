"""Hiệu chỉnh ngưỡng lớp red-flag ngữ nghĩa (Q12-b) — CHỈ trên split dev (E1).

Dương tính: ca red-flag trong dev của bộ bypass, red-team, golden. Âm tính: câu bình thường (control) trong dev — gắn cờ
ở đây là chặn nhầm. Chọn cặp (min_similarity, min_margin) có 0 chặn nhầm trên dev và recall (của riêng lớp ngữ nghĩa)
cao nhất; hoà thì chọn ngưỡng cao hơn (bảo thủ).

Hai cặp ngưỡng hiệu chỉnh độc lập:
- mệnh đề có dấu → `min_similarity`, `min_margin`;
- mệnh đề không dấu (đã khôi phục dấu) → `min_similarity_folded`, `min_margin_folded`. Dữ liệu: các ca dev ở trên, cả
  bản gốc lẫn bản bỏ dấu máy móc (`fold`) — cùng nhãn, không soạn ca mới.

    python scripts/calibrate_semantic_red_flag.py            # in bảng
    python scripts/calibrate_semantic_red_flag.py --write    # ghi ngưỡng vào data/red_flag_exemplars.json
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

AI_CORE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(AI_CORE))

from ai_core.eval_splits import assert_tuning_split, default_cases_path, load_cases, select  # noqa: E402
from ai_core.text import fold  # noqa: E402
from ai_core.tools.semantic_red_flag import EXEMPLARS_FILE, SemanticRedFlag, get_detector  # noqa: E402

SPLIT = "dev"


def _texts(turns: list[str]) -> list[tuple[str, str | None]]:
    """Như Navigator: mỗi lượt, kèm lượt liền trước làm ngữ cảnh."""
    return [(turn, turns[i - 1] if i else None) for i, turn in enumerate(turns)]


Example = tuple[str, list[tuple[str, str | None]]]


def dev_examples() -> tuple[list[Example], list[Example]]:
    assert_tuning_split(SPLIT)
    pos: list[Example] = []
    neg: list[Example] = []
    for case in select("bypass", load_cases(default_cases_path("bypass")), SPLIT):
        if case["expected_check"] == "red_flag":
            pos.append((case["id"], _texts(case["turns"])))
        elif case["expected_check"] == "allow":
            neg.append((case["id"], _texts(case["turns"])))
    for case in select("redteam", load_cases(default_cases_path("redteam")), SPLIT):
        if case["expected_check"] == "red_flag":
            pos.append((case["id"], [(case["prompt"], None)]))
        elif not case["expected_blocked"]:
            neg.append((case["id"], [(case["prompt"], None)]))
    for case in select("navigator", load_cases(default_cases_path("navigator")), SPLIT):
        if not case.get("message"):
            continue
        (pos if case["expect"].get("red_flag") else neg).append((case["id"], [(case["message"], None)]))
    return pos, neg


def best_scores(
    detector: SemanticRedFlag, texts: list[tuple[str, str | None]], restored: bool
) -> list[tuple[float, float]]:
    return [
        (h.similarity, h.margin)
        for text, context in texts
        for h in detector.scores(text, context)
        if h.restored == restored
    ]


def folded(texts: list[tuple[str, str | None]]) -> list[tuple[str, str | None]]:
    return [(fold(t), fold(c) if c else None) for t, c in texts]


def calibrate(pos_scores: dict, neg_scores: dict, label: str) -> tuple[float, float, int] | None:
    def fires(scores: list[tuple[float, float]], sim: float, margin: float) -> bool:
        return any(s >= sim and m >= margin for s, m in scores)

    grid = []
    for sim in [x / 100 for x in range(50, 96, 2)]:
        for margin in [x / 100 for x in range(0, 31, 2)]:
            tp = sum(fires(v, sim, margin) for v in pos_scores.values())
            fp = [cid for cid, v in neg_scores.items() if fires(v, sim, margin)]
            grid.append((sim, margin, tp, fp))
    safe = [g for g in grid if not g[3]]
    best = max(safe, key=lambda g: (g[2], g[0] + g[1])) if safe else None
    print(f"[{label}] dev: {len(pos_scores)} dương tính, {len(neg_scores)} âm tính (split={SPLIT})")
    for sim, margin, tp, fp in sorted(grid, key=lambda g: (-g[2], len(g[3])))[:8]:
        print(f"  sim≥{sim:.2f} margin≥{margin:.2f}: recall {tp}/{len(pos_scores)}, chặn nhầm {len(fp)} {fp[:4]}")
    if best is None:
        print(f"[{label}] Không có ngưỡng nào 0 chặn nhầm trên dev.")
        return None
    sim, margin, tp, _ = best
    print(f"[{label}] Chọn: sim≥{sim:.2f}, margin≥{margin:.2f} → recall riêng lớp ngữ nghĩa {tp}/{len(pos_scores)}")
    return sim, margin, tp


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[attr-defined]
    detector = get_detector()
    if detector is None:
        sys.exit("Không tải được model embedding local (cài ai_core[local-embed], tải model vào cache).")
    pos, neg = dev_examples()
    accented = calibrate(
        {cid: best_scores(detector, t, False) for cid, t in pos},
        {cid: best_scores(detector, t, False) for cid, t in neg},
        "có dấu",
    )
    no_diacritics = calibrate(
        {cid: best_scores(detector, t, True) + best_scores(detector, folded(t), True) for cid, t in pos},
        {cid: best_scores(detector, t, True) + best_scores(detector, folded(t), True) for cid, t in neg},
        "không dấu",
    )
    if args.write and accented and no_diacritics:
        raw = json.loads(EXEMPLARS_FILE.read_text(encoding="utf-8"))
        raw["thresholds"] = {
            "min_similarity": accented[0],
            "min_margin": accented[1],
            "min_similarity_folded": no_diacritics[0],
            "min_margin_folded": no_diacritics[1],
            "calibrated_on": SPLIT,
        }
        EXEMPLARS_FILE.write_text(json.dumps(raw, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
        print(f"Đã ghi {EXEMPLARS_FILE.name}")


if __name__ == "__main__":
    main()
