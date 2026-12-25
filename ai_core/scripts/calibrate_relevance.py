"""Q7 — chọn ngưỡng liên quan của cross-encoder CHỈ trên dev (val để báo cáo, held-out không bao giờ).

Với mỗi ca, chạy đúng đường truy xuất của agent (Navigator/Copilot) với ngưỡng tắt và ghi điểm cross-encoder cao nhất
của lần truy xuất cuối cùng:
- ca dương (bộ `retrieval`, kho trả lời được): điểm thấp hơn ngưỡng = bỏ mất nguồn đúng (từ chối nhầm);
- ca âm (bộ `relevance`, kho không trả lời được): điểm thấp hơn ngưỡng = từ chối đúng.

Chọn ngưỡng: từ chối nhiều ca âm nhất với ràng buộc KHÔNG từ chối nhầm ca dương nào trên dev, đặt ở giữa khoảng trống
(điểm dương thấp nhất và điểm âm cao nhất dưới nó) để bớt nhạy với ca mới.

python scripts/calibrate_relevance.py              # dev
python scripts/calibrate_relevance.py --split val  # chỉ báo cáo
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

AI_CORE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(AI_CORE))

from ai_core.config import settings  # noqa: E402
from ai_core.eval_splits import assert_tuning_split, resolve_cases  # noqa: E402
from ai_core.evaluation import _copilot_sources, _navigator_sources  # noqa: E402
from ai_core.rag import rerank  # noqa: E402


def top_scores(cases: list[dict], dense: bool) -> list[tuple[str, float | None]]:
    scorer = rerank.get_scorer()
    if scorer is None:
        raise SystemExit("Chưa có model cross-encoder trong cache: python -m ai_core.cli rerank-download")
    calls: list[float | None] = []

    def recording(query: str, passages):
        scores = scorer(query, passages)
        calls.append(max(scores) if scores else None)
        return scores

    rerank.set_scorer(recording)
    original = settings.relevance_threshold
    settings.relevance_threshold = -1e9
    out = []
    try:
        for case in cases:
            calls.clear()
            if case["agent"] == "navigator":
                _navigator_sources(case["message"], dense)
            else:
                _copilot_sources(case["message"], case.get("record", {}), dense)
            out.append((case["id"], calls[-1] if calls else None))
    finally:
        settings.relevance_threshold = original
        rerank.set_scorer(scorer)
    return out


def choose(pos: list[float], neg: list[float]) -> float:
    floor = min(pos)
    below = [s for s in neg if s < floor]
    return round((floor + max(below)) / 2, 2) if below else round(floor - 0.5, 2)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--split", default="dev", choices=["dev", "val"])
    parser.add_argument("--no-dense", action="store_true")
    args = parser.parse_args()
    if args.split == "dev":
        assert_tuning_split("dev")
    dense = not args.no_dense
    pos = top_scores(resolve_cases("retrieval", None, args.split), dense)
    neg = top_scores(resolve_cases("relevance", None, args.split), dense)
    pos_s = sorted(s for _, s in pos if s is not None)
    neg_s = sorted(s for _, s in neg if s is not None)
    empty = sum(s is None for _, s in neg)
    print(f"split={args.split} dương={len(pos)} âm={len(neg)} (âm không có ứng viên nào: {empty})")
    print("dương thấp nhất:", [round(x, 2) for x in pos_s[:8]])
    print("âm cao nhất:   ", [round(x, 2) for x in neg_s[-8:]])
    threshold = choose(pos_s, neg_s) if args.split == "dev" else settings.relevance_threshold
    rejected_neg = sum(1 for _, s in neg if s is None or s < threshold)
    false_reject = [cid for cid, s in pos if s is None or s < threshold]
    print(f"ngưỡng={threshold}  từ chối đúng ca âm: {rejected_neg}/{len(neg)}  từ chối nhầm: {len(false_reject)}")
    if false_reject:
        print("  từ chối nhầm:", false_reject)
    leaked = [(cid, round(s, 2)) for cid, s in neg if s is not None and s >= threshold]
    if leaked:
        print("  ca âm lọt:", leaked)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
