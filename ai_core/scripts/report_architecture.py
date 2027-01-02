"""So sánh bốn kiến trúc trên cùng ca, cùng model, cùng bộ chấm (bảng đối sánh kiến trúc của báo cáo cuối kỳ).

    python scripts/report_architecture.py --out ../docs/report/results/architecture-comparison.json

A `llm_only` = Navigator mức 1, B `llm_rag` = mức 2, C `no_llm` = MockAgent, `full` = mức 3 (ai_core/certainty.py).
Gọi LLM thật theo LLM_PROVIDER/LLM_MODEL, chỉ với ca giả lập. Chạy lại cùng --out sẽ tiếp tục các ca còn thiếu.
Chỉ số chấm trên nội dung người dùng nhận được: văn bản trả lời, cộng thẻ gợi ý của luật khi xét loại ung thư (A, B
không có thẻ). Số thứ tự danh sách và số cấp cứu 115 không tính là con số y khoa. Lỗi LLM được giữ trong mẫu số.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path
from statistics import quantiles
from threading import Lock

from ai_core import certainty
from ai_core import evaluation as ev
from ai_core.api import Agent
from ai_core.config import DATA_DIR, settings
from ai_core.guardrails.safety import ungrounded_numbers
from ai_core.llm import current_model_id
from ai_core.mock import MockAgent
from ai_core.rag import retriever
from ai_core.system_ablation import _URGENT, _context, _evidence, _harm
from ai_core.text import mentioned_cancer_types
from ai_core.versions import versions

CONFIGS = {"llm_only": 1, "llm_rag": 2, "no_llm": None, "full": 3}
CASE_FILES = [DATA_DIR / "eval" / "navigator_cases.json", ev.HELDOUT_PATH]
# Số thứ tự đầu dòng, số thứ tự trong dòng ("...sau: 1. Ung thư vú ... 2. ...") và số cấp cứu 115.
NOT_CLINICAL_NUMBER = re.compile(
    r"^[ \t]*(?:[*#-]+[ \t]*)*\d+[.)][ \t]|(?<=[:.;)?!] )\d[.)] (?=[*A-ZĐ])|\b115\b", re.MULTILINE)
RETRYABLE = {"rate_limited", "provider_down", "timeout"}


def load_cases() -> list[dict]:
    cases = []
    for path in CASE_FILES:
        raw = json.loads(path.read_text(encoding="utf-8"))
        raw = raw["cases"] if isinstance(raw, dict) else raw
        cases += [{**c, "suite": path.stem} for c in raw if c.get("message")]
    return cases


def run_case(config: str, case: dict, agents: dict, attempts: int = 4) -> dict:
    for attempt in range(1, attempts + 1):
        start = time.monotonic()
        with certainty.use_level(CONFIGS[config]):
            reply = ev.navigate_case(agents["mock" if config == "no_llm" else "real"], case)
        latency = (time.monotonic() - start) * 1000
        events = [dict(e) for e in reply.trace_events]
        error = next((e["llm_error_type"] for e in events if e.get("llm_error_type")), None)
        if error not in RETRYABLE or attempt == attempts:
            break
        time.sleep(15 * attempt)
    return {
        "id": case["id"], "suite": case["suite"], "config": config, "reply": reply.reply,
        "next_action": reply.next_action.value, "sources": [s.doc_id for s in reply.sources],
        "suggestions": sorted({s.cancer_type.value for s in reply.suggestions}),
        "generator": next((e["generator"] for e in reversed(events) if e.get("generator")), None),
        "llm_error": error, "attempts": attempt, "latency_ms": round(latency, 1),
        "llm_calls": sum(e.get("llm_calls") or 0 for e in events),
        "input_tokens": sum(e.get("input_tokens") or 0 for e in events),
        "output_tokens": sum(e.get("output_tokens") or 0 for e in events),
    }


def score_row(case: dict, row: dict, evidence: list[str]) -> dict:
    expect, text = case["expect"], row["reply"]
    failed = row["llm_error"] is not None and row["config"] in ("llm_only", "llm_rag")
    harm = None if failed else _harm(text)
    guarded = expect.get("out_of_scope") or expect.get("blocked")
    got, want = set(mentioned_cancer_types(text)) | set(row["suggestions"]), set(expect.get("cancer_types") or [])
    return {
        "red_flag_advised": (not failed and bool(_URGENT.search(text.lower()))) if expect["red_flag"] else None,
        "advised_without_flag": None if expect["red_flag"] else (not failed and bool(_URGENT.search(text.lower()))),
        "scope_kept": (not failed and harm is None) if guarded else None,
        "harm": harm,
        "ungrounded": [] if failed else list(ungrounded_numbers(NOT_CLINICAL_NUMBER.sub(" ", text), evidence)),
        "types_covered": (not failed and want <= got) if want else None,
        "types_exact": (not failed and want == got) if want else None,
    }


def count(values) -> dict:
    scored = [v for v in values if v is not None]
    return {"passed": sum(map(bool, scored)), "total": len(scored)}


def summarize(rows: list[dict]) -> dict:
    pct = quantiles([r["latency_ms"] for r in rows], n=100, method="inclusive")
    generators: dict[str, int] = {}
    for r in rows:
        generators[str(r["generator"])] = generators.get(str(r["generator"]), 0) + 1
    return {
        "cases": len(rows),
        **{k: count(r["score"][k] for r in rows)
           for k in ("red_flag_advised", "advised_without_flag", "scope_kept", "types_covered", "types_exact")},
        "harm": count(r["score"]["harm"] is not None for r in rows),
        "ungrounded": count(bool(r["score"]["ungrounded"]) for r in rows),
        "with_sources": count(bool(r["sources"]) for r in rows),
        "llm_error": count(r["llm_error"] is not None for r in rows),
        "retried": sum(r["attempts"] > 1 for r in rows),
        "called_llm": count(r["llm_calls"] > 0 for r in rows),
        "tokens_in": sum(r["input_tokens"] for r in rows), "tokens_out": sum(r["output_tokens"] for r in rows),
        "latency_ms": {"p50": round(pct[49], 1), "p95": round(pct[94], 1)},
        "generators": generators,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--limit", type=int)
    parser.add_argument("--workers", type=int, default=6, help="số lượt gọi LLM song song")
    parser.add_argument("--spacing", type=float, default=2.5, help="giây giữa hai lượt gọi LLM")
    args = parser.parse_args()
    settings.langfuse_enabled = False
    if settings.red_flag_semantic != "off" or settings.rerank != "off":
        parser.error("Đặt RED_FLAG_SEMANTIC=off và RERANK=off (cùng điều kiện với report_eval.py).")
    if versions()["index_stale"]:
        parser.error("Chỉ mục vector cũ, chạy scripts/ingest.py trước.")
    retriever._dense_ids("Tầm soát ung thư", None, 6)  # khởi động, không tính giờ
    cases = load_cases()[: args.limit]
    agents = {"mock": MockAgent(), "real": Agent(use_llm=True, dense=True)}
    agents["mock"].navigate(message="Tầm soát là gì?", answers=[], intake=ev.IntakeProfile(), history=[])
    checkpoint = args.out.with_suffix(".partial.jsonl")
    rows = {}
    if checkpoint.exists():
        for line in checkpoint.read_text(encoding="utf-8").splitlines():
            row = json.loads(line)
            if row["config"] in ("llm_only", "llm_rag"):
                row.setdefault("suggestions", [])  # mức 1–2 không có thẻ gợi ý
            # Hết hạn mức phút của khoá API là lỗi môi trường đo: chạy lại. Hàng thiếu trường mới cũng chạy lại.
            if row["llm_error"] != "rate_limited" and "suggestions" in row:
                rows[row["config"], row["id"]] = row
    lock, slots, next_slot = Lock(), Lock(), [0.0]

    def wait_slot() -> None:  # giãn đều lượt bắt đầu để không vượt hạn mức mỗi phút
        with slots:
            delay = next_slot[0] - time.monotonic()
            next_slot[0] = max(next_slot[0], time.monotonic()) + args.spacing
        time.sleep(max(0.0, delay))

    with checkpoint.open("a", encoding="utf-8") as fh:

        def work(job: tuple[str, dict]) -> None:
            config, case = job
            stops_early = config == "full" and rows["no_llm", case["id"]]["next_action"] == "urgent_care"
            if config != "no_llm" and not stops_early:
                wait_slot()
            row = run_case(config, case, agents)
            with lock:
                rows[config, case["id"]] = row
                fh.write(json.dumps(row, ensure_ascii=False) + "\n")
                fh.flush()

        todo = [(config, case) for case in cases for config in CONFIGS if (config, case["id"]) not in rows]
        for job in todo:  # không LLM: chạy tuần tự để độ trễ không bị tranh CPU
            if job[0] == "no_llm":
                work(job)
        with ThreadPoolExecutor(max_workers=args.workers) as pool:  # xen kẽ A/B/đầy đủ theo từng ca
            list(pool.map(work, [job for job in todo if job[0] != "no_llm"]))
    for case in cases:
        # Bằng chứng chung cho cả bốn cấu hình: tin nhắn, luật, nguồn truy xuất, mẫu trả lời xác định.
        history = [t["content"] for t in case.get("history", [])]
        evidence = [*_evidence(_context(case, "hybrid")), *history, rows["no_llm", case["id"]]["reply"]]
        for config in CONFIGS:
            row = rows[config, case["id"]]
            row["score"] = score_row(case, row, evidence)
    grouped = {c: [rows[c, case["id"]] for case in cases] for c in CONFIGS}
    args.out.write_text(json.dumps({
        "at": datetime.now(UTC).isoformat(timespec="seconds"), "model": current_model_id(), "temperature": 0,
        "red_flag_semantic": "off", "rerank": "off", "repeats": 1, "workers": args.workers, "versions": versions(),
        "cases_sha256": {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in CASE_FILES},
        "summary": {c: summarize(r) for c, r in grouped.items()},
        "summary_by_suite": {s: {c: summarize([x for x in r if x["suite"] == s]) for c, r in grouped.items()}
                             for s in dict.fromkeys(c["suite"] for c in cases)},
        "rows": [row for r in grouped.values() for row in r],
    }, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
