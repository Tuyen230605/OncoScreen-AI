"""T1 (IMPROVEMENT_PLAN.md, E1): đổi `vinh-data/evaluation/retrieval_eval.jsonl` sang định dạng `retrieval_cases.json`.

Chỉ đổi KHUNG, không sửa câu hỏi hay từ khoá kỳ vọng (nội dung do đội dữ liệu soạn, dự kiến làm held-out).
Script cố ý chỉ in số liệu tổng hợp và id ca, không in câu hỏi, để người chạy (nhóm AI Core) không đọc held-out.

Những gì cần người (đội dữ liệu) quyết định được đánh dấu trong `review` của từng ca:
- `intent`: chưa gán (bộ gốc không có), cần gán một trong timing|risk|procedure|harms|vietnam|special.
- `not_answerable_in_corpus`: không từ khoá kỳ vọng nào có trong tài liệu đúng loại ung thư → ứng viên
  `expect_insufficient` (dùng cho relevance threshold, Q7) hoặc từ khoá cần sửa cho khớp kho.
- `english_query_routed_to_copilot`: câu tiếng Anh, Navigator chỉ đọc tài liệu tiếng Việt → đưa sang Copilot
  với hồ sơ mặc định.
- `forbidden_keywords_unsupported`: eval hiện chưa đọc từ khoá bị cấm (giữ ở `forbid_terms`).
- `near_duplicate_of_dev`: gần trùng một ca trong `retrieval_cases.json` (dev) → nên bỏ khỏi held-out.

python scripts/convert_vinh_retrieval.py            # ghi data/eval/staging/heldout_retrieval_vinh.json
"""

from __future__ import annotations

import json
import re
import sys
import unicodedata
from collections import Counter
from pathlib import Path

AI_CORE = Path(__file__).resolve().parents[1]
REPO = AI_CORE.parent
sys.path.insert(0, str(AI_CORE))

from ai_core.rag.corpus import load_chunks  # noqa: E402
from ai_core.text import fold  # noqa: E402

SRC = REPO / "vinh-data" / "evaluation" / "retrieval_eval.jsonl"
DEV = AI_CORE / "data" / "eval" / "retrieval_cases.json"
OUT = AI_CORE / "data" / "eval" / "staging" / "heldout_retrieval_vinh.json"
CANCER_TYPES = {"breast", "cervical", "colorectal", "lung", "liver", "prostate", "other"}
DEFAULT_GENDER = {"breast": "female", "cervical": "female", "prostate": "male"}
NAVIGATOR_FORBID = ["audience=clinician", "language=en"]  # giống 108 ca độ phủ hiện có
NEAR_DUP_JACCARD = 0.8


def _norm(text: str) -> str:
    return unicodedata.normalize("NFC", text).casefold()


def _has_diacritics(text: str) -> bool:
    return fold(text) != text.casefold()


def _shingles(text: str, n: int = 3) -> set[str]:
    t = re.sub(r"\s+", " ", fold(text)).strip()
    return {t[i : i + n] for i in range(max(1, len(t) - n + 1))}


def _jaccard(a: set[str], b: set[str]) -> float:
    return len(a & b) / len(a | b) if a | b else 0.0


def _section_texts() -> dict[str, list[str]]:
    """cancer_type → văn bản các mục (so khớp giống `_term_hit` trong evaluation.py: có dấu, nguyên cụm)."""
    by_type: dict[str, list[str]] = {}
    for chunk in load_chunks():
        by_type.setdefault(chunk.meta.get("cancer_type", ""), []).append(_norm(chunk.content))
    return by_type


def _term_in(texts: list[str], term: str) -> bool:
    pattern = re.compile(rf"(?<!\w){re.escape(_norm(term))}(?!\w)")
    return any(pattern.search(t) for t in texts)


def convert() -> dict:
    rows = [json.loads(line) for line in SRC.read_text(encoding="utf-8").splitlines() if line.strip()]
    dev = json.loads(DEV.read_text(encoding="utf-8"))["cases"]
    dev_shingles = {c["id"]: _shingles(c["message"]) for c in dev}
    texts = _section_texts()

    cases = []
    for row in rows:
        cancer_type = row["cancer_type"]
        assert cancer_type in CANCER_TYPES, (row["id"], cancer_type)
        query, terms = row["query"], list(row["expected_keywords"])
        review: list[str] = ["intent_unlabeled"]
        allowed = texts.get(cancer_type, []) + (texts.get("other", []) if cancer_type != "other" else [])
        found = [t for t in terms if _term_in(allowed, t)]
        if not found:
            review.append("not_answerable_in_corpus")
        english = row["language"] != "vi"
        case: dict = {
            "id": f"H-{row['id']}",
            "source_id": row["id"],
            "agent": "copilot" if english else "navigator",
            "message": query,
            "cancer_type": cancer_type,
            "intent": "?",
            "style": "tiếng_anh" if english else ("có_dấu" if _has_diacritics(query) else "không_dấu"),
            "expect_terms": terms,
            "forbid": [] if english else list(NAVIGATOR_FORBID),
            "terms_found_in_corpus": len(found),
        }
        if english:
            review.append("english_query_routed_to_copilot")
            case["record"] = {"age": 55, "gender": DEFAULT_GENDER.get(cancer_type, "other")}
        if row.get("forbidden_keywords"):
            review.append("forbidden_keywords_unsupported")
            case["forbid_terms"] = list(row["forbidden_keywords"])
        q = _shingles(query)
        dups = [i for i, s in dev_shingles.items() if _jaccard(q, s) >= NEAR_DUP_JACCARD]
        if dups:
            review.append("near_duplicate_of_dev")
            case["near_duplicate_of"] = dups
        case["review"] = review
        cases.append(case)

    return {
        "version": "0.1-staging",
        "notes": (
            "Held-out truy xuất (E1), đổi khung tự động từ vinh-data/evaluation/retrieval_eval.jsonl bằng "
            "scripts/convert_vinh_retrieval.py. Câu hỏi và từ khoá giữ nguyên bản đội dữ liệu. "
            "CHƯA dùng được làm held-out "
            "cho tới khi đội dữ liệu xử lý mọi mục trong `review` và Q4 (cách lưu) được chốt. Định dạng như "
            "retrieval_cases.json; trường thêm: source_id, terms_found_in_corpus, forbid_terms, review."
        ),
        "provenance": {
            "author": "đội dữ liệu (vinh-data)",
            "converted_by": "Claude (chỉ đổi khung; không đọc câu hỏi)",
            "source": "vinh-data/evaluation/retrieval_eval.jsonl",
        },
        "cases": cases,
    }


def main() -> None:
    data = convert()
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    cases = data["cases"]
    flags = Counter(flag for c in cases for flag in c["review"])
    print(f"Ghi {OUT.relative_to(REPO)}: {len(cases)} ca")
    print("agent:", dict(Counter(c["agent"] for c in cases)))
    print("style:", dict(Counter(c["style"] for c in cases)))
    print("cancer_type:", dict(Counter(c["cancer_type"] for c in cases)))
    print("review:", dict(flags))
    for flag in ("not_answerable_in_corpus", "near_duplicate_of_dev", "forbidden_keywords_unsupported"):
        ids = [c["id"] for c in cases if flag in c["review"]]
        if ids:
            print(f"  {flag}: {', '.join(ids)}")
    print("Sẵn sàng làm held-out (chỉ còn thiếu intent):", sum(1 for c in cases if c["review"] == ["intent_unlabeled"]))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
