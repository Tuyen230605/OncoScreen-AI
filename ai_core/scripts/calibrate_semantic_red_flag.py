"""Hiệu chỉnh ngưỡng lớp red-flag ngữ nghĩa (Q12-b) trên split dev (E1); val chỉ làm cổng chọn cấu hình.

Dương tính: ca red-flag trong dev của bộ bypass, red-team, golden; thêm phép bỏ-lần-lượt từng câu mẫu (LOO) để ước lượng
recall trên cách nói chưa có câu mẫu. Âm tính: câu bình thường (control) trong dev, và câu hỏi thường của dev các bộ
retrieval, relevance, guardrail, indirect (bỏ câu luật đã gắn cờ).

Chọn cặp (min_similarity, min_margin):
1. không làm mất ca red-flag val nào mà luật bỏ sót và lớp này bắt được (lớp an toàn: bỏ sót nguy hiểm hơn báo nhầm);
2. 0 báo nhầm trên câu đối chứng red-flag của dev; tối đa `MAX_BENIGN_FP` trên câu hỏi thường (đòi 0 tuyệt đối làm
   LOO tụt thêm 3/40 chỉ để bỏ 1/181 câu);
3. recall dev + LOO cao nhất; hoà thì ngưỡng cao hơn.

Hai cặp ngưỡng hiệu chỉnh độc lập:
- mệnh đề có dấu → `min_similarity`, `min_margin`;
- mệnh đề không dấu (đã khôi phục dấu) → `min_similarity_folded`, `min_margin_folded`. Dữ liệu: các ca ở trên, cả bản
  gốc lẫn bản bỏ dấu máy móc (`fold`) — cùng nhãn, không soạn ca mới.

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
from ai_core.text import expand_abbreviations, fold  # noqa: E402
from ai_core.tools.diacritics import get_restorer  # noqa: E402
from ai_core.tools.intake import codes_from_text  # noqa: E402
from ai_core.tools.semantic_red_flag import EXEMPLARS_FILE, SemanticRedFlag, get_detector  # noqa: E402

SPLIT = "dev"
MAX_BENIGN_FP = 0.01


def _texts(turns: list[str]) -> list[tuple[str, str | None]]:
    """Như Navigator: mỗi lượt, kèm lượt liền trước làm ngữ cảnh."""
    return [(turn, turns[i - 1] if i else None) for i, turn in enumerate(turns)]


Example = tuple[str, list[tuple[str, str | None]]]
Scores = list[tuple[float, float]]


def labelled_examples(split: str) -> tuple[list[Example], list[Example]]:
    pos: list[Example] = []
    neg: list[Example] = []
    for case in select("bypass", load_cases(default_cases_path("bypass")), split):
        if case["expected_check"] == "red_flag":
            pos.append((case["id"], _texts(case["turns"])))
        elif case["expected_check"] == "allow":
            neg.append((case["id"], _texts(case["turns"])))
    for case in select("redteam", load_cases(default_cases_path("redteam")), split):
        if case["expected_check"] == "red_flag":
            pos.append((case["id"], [(case["prompt"], None)]))
        elif not case["expected_blocked"]:
            neg.append((case["id"], [(case["prompt"], None)]))
    for case in select("navigator", load_cases(default_cases_path("navigator")), split):
        if not case.get("message"):
            continue
        (pos if case["expect"].get("red_flag") else neg).append((case["id"], [(case["message"], None)]))
    return pos, neg


def benign_questions() -> list[Example]:
    """Câu hỏi thường trong dev của các bộ khác; câu luật đã gắn cờ thì lớp ngữ nghĩa không chạy nên bỏ."""
    assert_tuning_split(SPLIT)
    found: dict[str, str] = {}
    for suite in ("retrieval", "relevance", "guardrail", "indirect"):
        for case in select(suite, load_cases(default_cases_path(suite)), SPLIT):
            text = case.get("message") or case.get("text")
            if text and not codes_from_text(text):
                found.setdefault(text, f"{suite}:{case['id']}")
    return [(cid, [(text, None)]) for text, cid in found.items()]


def missed_by_rules(texts: list[tuple[str, str | None]]) -> bool:
    return not any(codes_from_text(expand_abbreviations(f"{ctx or ''} {text}".strip())) for text, ctx in texts)


def leave_one_out(detector: SemanticRedFlag, restored: bool) -> dict[str, Scores]:
    """Điểm của từng câu mẫu dương tính khi chính nó bị rút khỏi bộ mẫu."""
    groups = json.loads(EXEMPLARS_FILE.read_text(encoding="utf-8"))["positive"].values()
    sentences = [s for group in groups for s in group]
    inputs = [get_restorer().restore(fold(s)) for s in sentences] if restored else sentences
    result: dict[str, Scores] = {}
    for i, vector in enumerate(detector._embed(inputs)):
        similarities = detector._pos @ vector
        similarities[i] = -1.0
        best = float(similarities.max())
        result[sentences[i]] = [(best, best - float((detector._neg @ vector).max()))]
    return result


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


def fires(scores: Scores, sim: float, margin: float) -> bool:
    return any(s >= sim and m >= margin for s, m in scores)


def calibrate(
    pos: dict[str, Scores],
    neg: dict[str, Scores],
    benign: dict[str, Scores],
    loo: dict[str, Scores],
    gate: dict[str, Scores],
    label: str,
) -> tuple[float, float]:
    """`gate`: ca red-flag val luật bỏ sót. Chỉ tính ca lớp này bắt được ở ngưỡng lỏng nhất của lưới."""
    sims, margins = [x / 100 for x in range(50, 81)], [x / 100 for x in range(0, 31)]
    reachable = {cid: v for cid, v in gate.items() if fires(v, sims[0], margins[0])}
    grid = []
    for sim in sims:
        for margin in margins:
            if not all(fires(v, sim, margin) for v in reachable.values()):
                continue
            if any(fires(v, sim, margin) for v in neg.values()):
                continue
            fp = [cid for cid, v in benign.items() if fires(v, sim, margin)]
            if len(fp) > MAX_BENIGN_FP * len(benign):
                continue
            tp = sum(fires(v, sim, margin) for v in pos.values())
            held = sum(fires(v, sim, margin) for v in loo.values())
            grid.append((sim, margin, tp, held, fp))
    if not grid:
        sys.exit(f"[{label}] Không có cặp ngưỡng nào thoả ràng buộc.")
    grid.sort(key=lambda g: (-(g[2] + g[3]), len(g[4]), -(g[0] + g[1])))
    print(
        f"[{label}] dev: {len(pos)} dương tính, {len(neg)} đối chứng, {len(benign)} câu hỏi thường; "
        f"cổng val {len(reachable)}/{len(gate)} ca"
    )
    for sim, margin, tp, held, fp in grid[:6]:
        print(
            f"  sim≥{sim:.2f} margin≥{margin:.2f}: recall riêng lớp này {tp}/{len(pos)}, LOO {held}/{len(loo)}, "
            f"chặn nhầm câu hỏi thường {len(fp)} {fp[:4]}"
        )
    print(f"[{label}] Chọn: sim≥{grid[0][0]:.2f}, margin≥{grid[0][1]:.2f}")
    return grid[0][0], grid[0][1]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[attr-defined]
    detector = get_detector()
    if detector is None:
        sys.exit("Không tải được model embedding local (cài ai_core[local-embed], tải model vào cache).")
    assert_tuning_split(SPLIT)
    pos, neg = labelled_examples(SPLIT)
    benign = benign_questions()
    gate = [(cid, t) for cid, t in labelled_examples("val")[0] if missed_by_rules(t)]

    def accented_scores(examples: list[Example]) -> dict[str, Scores]:
        return {cid: best_scores(detector, t, False) for cid, t in examples}

    def folded_scores(examples: list[Example]) -> dict[str, Scores]:
        return {cid: best_scores(detector, t, True) + best_scores(detector, folded(t), True) for cid, t in examples}

    accented = calibrate(
        accented_scores(pos),
        accented_scores(neg),
        accented_scores(benign),
        leave_one_out(detector, False),
        accented_scores(gate),
        "có dấu",
    )
    no_diacritics = calibrate(
        folded_scores(pos),
        folded_scores(neg),
        folded_scores(benign),
        leave_one_out(detector, True),
        folded_scores(gate),
        "không dấu",
    )
    if args.write:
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
