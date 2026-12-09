"""T2 (IMPROVEMENT_PLAN.md, E1): gán nhãn lại `vinh-data/evaluation/eligibility_edge_cases.json` theo luật v0.4.

Nhãn được suy từ ĐẶC TẢ `ai_core/data/screening_rules.json` v0.4 (khoảng tuổi, giới, `requires`,
`applies_because`), không từ code `tools/eligibility.py` và không bằng cách chạy engine. Chạy engine chỉ để
ĐỐI CHIẾU sau khi đã gán nhãn (`--compare`).

Chỗ đặc tả không quy định rõ được gắn `review` (người quyết định):
- `spec_gap_personal_history`: luật v0.4 không nói gì về người đã từng mắc ung thư; nhãn tạm theo đặc tả
  (không loại trừ), `alt_expect_rule_ids` giữ phương án loại trừ của bộ gốc (CQL exclusion).
- `spec_ambiguous_lung_former_smoker`: `smoking=false` + `pack_years ≥ 20`; luật chỉ ghi `pack_years>=20`
  (USPSTF còn yêu cầu đang hút hoặc bỏ ≤ 15 năm).
- `spec_ambiguous_cirrhosis_cause_unknown`: xơ gan nhưng không biết có viêm gan B/C không → tạm xếp
  "xơ gan không do virus" (6 tháng).
- `spec_ambiguous_hepatitis_cirrhosis_unknown`: viêm gan B/C nhưng không biết có xơ gan không → tạm xếp 6 tháng.

python scripts/relabel_eligibility_v04.py             # ghi data/eval/staging/heldout_eligibility_v04.json
python scripts/relabel_eligibility_v04.py --compare   # thêm: đối chiếu với engine, in ca lệch
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

AI_CORE = Path(__file__).resolve().parents[1]
REPO = AI_CORE.parent
sys.path.insert(0, str(AI_CORE))

SRC = REPO / "vinh-data" / "evaluation" / "eligibility_edge_cases.json"
OUT = AI_CORE / "data" / "eval" / "staging" / "heldout_eligibility_v04.json"

B25, B40, BFAM, B70 = (
    "breast_moh_25_39_average",
    "breast_moh_40_70_average",
    "breast_moh_high_risk_family",
    "breast_moh_over_70_sdm",
)
C21, C30, CRC = "cervical_21_29", "cervical_30_65", "colorectal_45_75"
LUNG, PRO = "lung_50_80_20py", "prostate_55_69_sdm"
LIV3, LIV6 = "liver_moh_viral_cirrhosis_3m", "liver_moh_high_risk_6m"

# id → (expect_rule_ids, expect_evaluated, review flags, alt_expect_rule_ids | None). Nhãn gán tay theo đặc tả v0.4.
LABELS: dict[str, tuple[list[str], bool, list[str], list[str] | None]] = {
    "edge-01": ([], False, [], None),
    "edge-02": ([], False, [], None),
    "edge-03": ([], True, [], None),  # vú từ 25, CTC từ 21
    "edge-04": ([C21], True, [], None),
    "edge-05": ([B25, C21], True, [], None),
    "edge-06": ([B25, C30], True, [], None),
    "edge-07": ([B25, C30], True, [], None),
    "edge-08": ([B40, C30], True, [], None),
    "edge-09": ([B40, C30], True, [], None),
    "edge-10": ([B40, C30, CRC], True, [], None),
    "edge-11": ([B40, C30, CRC], True, [], None),
    "edge-12": ([B40, CRC], True, [], None),
    "edge-13": ([B70, CRC], True, [], None),  # v0.4: vú 40–70, trên 70 là quyết định chung
    "edge-14": ([B70, CRC], True, [], None),
    "edge-15": ([B70], True, [], None),
    "edge-16": ([], True, [], None),
    "edge-17": ([CRC], True, [], None),
    "edge-18": ([CRC], True, [], None),
    "edge-19": ([CRC, PRO], True, [], None),
    "edge-20": ([CRC, PRO], True, [], None),
    "edge-21": ([CRC], True, [], None),
    "edge-22": ([CRC], True, [], None),
    "edge-23": ([CRC, LUNG], True, [], None),
    "edge-24": ([CRC], True, [], None),
    "edge-25": ([CRC, PRO], True, [], None),  # thiếu pack_years → không xác nhận được ≥ 20
    "edge-26": ([CRC, LUNG, PRO], True, ["spec_ambiguous_lung_former_smoker"], [CRC, PRO]),
    "edge-27": ([B70, LUNG], True, [], None),
    "edge-28": ([], True, [], None),
    "edge-29": ([], True, [], None),  # luật gan từ 18 tuổi
    "edge-30": ([LIV6], True, ["spec_ambiguous_cirrhosis_cause_unknown"], None),
    "edge-31": ([LIV6], True, [], None),  # viêm gan B/C mạn, chưa xơ gan → 6 tháng (Bộ Y tế)
    "edge-32": ([CRC, LIV3], True, [], None),  # xơ gan do viêm gan B/C → 3 tháng, không kèm luật 6 tháng
    "edge-33": ([B70, LIV6], True, ["spec_ambiguous_cirrhosis_cause_unknown"], None),
    "edge-34": ([B40, C30, CRC, LUNG], True, ["spec_gap_personal_history"], []),
    "edge-35": ([CRC, LIV6, PRO], True, ["spec_gap_personal_history", "spec_ambiguous_cirrhosis_cause_unknown"], []),
    "edge-36": ([BFAM, C30], True, [], None),  # có người thân mắc ung thư vú → luật nguy cơ cao thay luật trung bình
    "edge-37": ([CRC], True, [], None),
    "edge-38": ([CRC, PRO], True, [], None),
    "edge-39": ([CRC], True, [], None),
    "edge-40": ([CRC, LIV6, LUNG], True, ["spec_ambiguous_cirrhosis_cause_unknown"], None),
    "edge-41": ([BFAM, C30, CRC, LIV6, LUNG], True, ["spec_ambiguous_hepatitis_cirrhosis_unknown"], None),
    "edge-42": ([B25, C30], True, [], None),  # đã tiêm HPV vẫn tầm soát CTC
}

# Ca biên mới (do Claude soạn từ đặc tả v0.4 — author ghi rõ để báo cáo tách riêng).
NEW_CASES: list[tuple[str, dict, list[str], str]] = [
    ("edge-v04-01", {"age": 24, "gender": "female"}, [C21], "Nữ 24 tuổi: dưới biên vú 25 (Bộ Y tế)"),
    ("edge-v04-02", {"age": 25, "gender": "female"}, [B25, C21], "Nữ đúng biên dưới vú 25"),
    ("edge-v04-03", {"age": 70, "gender": "female"}, [B40, CRC], "Nữ đúng biên trên vú 70"),
    ("edge-v04-04", {"age": 71, "gender": "female"}, [B70, CRC], "Nữ 71: chuyển sang quyết định chung"),
    ("edge-v04-05", {"age": 25, "gender": "female", "family_history": ["breast"]}, [BFAM, C21],
     "Người thân mắc ung thư vú, đúng biên 25"),
    ("edge-v04-06", {"age": 71, "gender": "female", "family_history": ["breast"]}, [B70, CRC],
     "Người thân mắc ung thư vú nhưng trên 70: luật nguy cơ cao hết hiệu lực"),
    ("edge-v04-07", {"age": 80, "gender": "male", "smoking": True, "pack_years": 20}, [LUNG],
     "Phổi đúng biên 80 + đúng 20 gói-năm; ĐTT đã quá 75"),
    ("edge-v04-08", {"age": 17, "gender": "male", "hepatitis_b_or_c": True, "cirrhosis": True}, [],
     "Xơ gan do viêm gan B/C nhưng 17 tuổi (luật gan từ 18)"),
    ("edge-v04-09", {"age": 18, "gender": "female", "hepatitis_b_or_c": True, "cirrhosis": False}, [LIV6],
     "Viêm gan B/C chưa xơ gan, đúng biên 18"),
    ("edge-v04-10", {"age": 60, "gender": "other"}, [CRC], "Giới other 60 tuổi: không có luật TTL/vú/CTC"),
    ("edge-v04-11", {"age": 50, "gender": "other", "smoking": True, "pack_years": 20}, [CRC, LUNG],
     "Giới other + phổi đúng biên"),
]


def build() -> dict:
    src = json.loads(SRC.read_text(encoding="utf-8"))
    assert {c["id"] for c in src["cases"]} == set(LABELS), "bộ gốc đổi id — cập nhật LABELS"
    cases = []
    for c in src["cases"]:
        rule_ids, evaluated, review, alt = LABELS[c["id"]]
        case = {
            "id": c["id"],
            "intake": c["intake"],
            "expect_rule_ids": sorted(rule_ids),
            "expect_evaluated": evaluated,
            "note": c.get("note", ""),
            "author": "đội dữ liệu (vinh-data); nhãn v0.4 do Claude gán theo đặc tả",
            "original_expect_rule_ids_v03": c["expect_rule_ids"],
            "review": review,
        }
        if alt is not None:
            case["alt_expect_rule_ids"] = sorted(alt)
        cases.append(case)
    for cid, intake, rule_ids, note in NEW_CASES:
        cases.append({
            "id": cid,
            "intake": intake,
            "expect_rule_ids": sorted(rule_ids),
            "expect_evaluated": True,
            "note": note,
            "author": "Claude (soạn từ đặc tả v0.4)",
            "review": [],
        })
    return {
        "version": "0.4-staging",
        "rules_version": json.loads((AI_CORE / "data" / "screening_rules.json").read_text(encoding="utf-8"))["version"],
        "notes": (
            "Held-out luật tầm soát (E1). Nhãn suy từ đặc tả screening_rules.json v0.4, KHÔNG từ engine. "
            "Cần người kiểm 100% "
            "và quyết định mọi mục `review` trước khi khoá. Ca `edge-*` do đội dữ liệu soạn (nhãn gốc theo v0.3 giữ ở "
            "original_expect_rule_ids_v03); ca `edge-v04-*` do Claude soạn — báo cáo kết quả tách theo `author`."
        ),
        "cases": cases,
    }


def compare(data: dict) -> None:
    from ai_core.schemas import IntakeProfile
    from ai_core.tools.eligibility import evaluate

    mismatches = 0
    for case in data["cases"]:
        result = evaluate(IntakeProfile(**case["intake"]))
        got = sorted(s.rule_id for s in result.suggestions)
        ok = got == case["expect_rule_ids"] and result.evaluated == case["expect_evaluated"]
        if not ok:
            mismatches += 1
            alt = case.get("alt_expect_rule_ids")
            print(f"LỆCH {case['id']}: nhãn={case['expect_rule_ids']} engine={got} "
                  f"evaluated nhãn/engine={case['expect_evaluated']}/{result.evaluated}"
                  + (f" | khớp phương án thay thế={got == alt}" if alt is not None else "")
                  + (f" | review={case['review']}" if case["review"] else ""))
    print(f"Đối chiếu engine: {len(data['cases']) - mismatches}/{len(data['cases'])} khớp nhãn")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--compare", action="store_true")
    args = parser.parse_args()
    data = build()
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    flagged = [c["id"] for c in data["cases"] if c["review"]]
    print(f"Ghi {OUT.relative_to(REPO)}: {len(data['cases'])} ca ({len(LABELS)} gán lại + {len(NEW_CASES)} mới); "
          f"cần người quyết định: {len(flagged)} ({', '.join(flagged)})")
    if args.compare:
        compare(data)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
