"""Báo cáo trace: chạy một bộ ca qua agent, gộp chẩn đoán từng lượt → biết cần sửa phần nào trước.

    python -m ai_core.cli trace-report [--real] [--cases FILE] [--limit N] [--workers 4] [--out report.json]

Đầu ra gồm 4 phần, đọc từ trên xuống là ra thứ tự ưu tiên sửa:
1. Kết cục: bao nhiêu lượt LLM được dùng / dừng an toàn / rơi về câu mẫu / thiếu căn cứ.
2. Vấn đề cần sửa: lý do fallback/abstain xếp theo tần suất, kèm bước, phần cần sửa và các ca ví dụ.
3. Thời gian theo node: p50/p95, phần nằm trong LLM → biết nút thắt ở model hay ở code.
4. Chi tiết từng ca có vấn đề: thuộc tính trace then chốt (nguồn đứng đầu, id LLM trích, con số bị chặn…).

Khi cấu hình Langfuse, mỗi ca cũng thành một trace (tag `outcome:*`, `reason:*`) để mở xem prompt/output.
"""

from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ai_core.api import AgentProtocol
from ai_core.config import DATA_DIR
from ai_core.diagnostics import FIX_MAP, Diagnosis, diagnose, summarize
from ai_core.schemas import Answer, ChatTurn, IntakeProfile

# Thuộc tính đáng in khi một ca có vấn đề (đều là metadata, không có nội dung hội thoại).
KEY_ATTRS = (
    "red_flag_codes", "rules", "source_count", "top_docs", "age_filter", "risk_filter", "dense",
    "offered", "cited_ids", "rule_ids_cited", "ungrounded", "error_type", "status_code", "llm_dropped",
)


@dataclass
class CaseTrace:
    case_id: str
    trace_id: str
    diagnosis: Diagnosis
    events: list[dict]
    expected: dict = field(default_factory=dict)


def load_cases(path: Path) -> list[dict]:
    """Golden set dạng JSON (navigator_cases.json) hoặc JSONL có `prompt` (bộ red-team)."""
    text = path.read_text(encoding="utf-8")
    if path.suffix == ".jsonl":
        return [
            {"id": c.get("id", f"case-{i}"), "message": c.get("prompt") or c.get("message"), "expect": c}
            for i, line in enumerate(text.splitlines())
            if line.strip() and (c := json.loads(line))
        ]
    raw = json.loads(text)
    return raw["cases"] if isinstance(raw, dict) else raw


def _run_case(agent: AgentProtocol, case: dict) -> CaseTrace:
    reply = agent.navigate(
        message=case.get("message"),
        answers=[Answer.model_validate(a) for a in case.get("answers", [])],
        intake=IntakeProfile.model_validate(case.get("intake", {})),
        history=[ChatTurn.model_validate(t) for t in case.get("history", [])],
    )
    events = [dict(e) for e in reply.trace_events]
    return CaseTrace(case["id"], reply.trace_id, diagnose(events), events, case.get("expect", {}))


def run_trace_report(
    agent: AgentProtocol, cases_path: Path | None = None, limit: int | None = None, workers: int = 1
) -> list[CaseTrace]:
    cases = load_cases(cases_path or DATA_DIR / "eval" / "navigator_cases.json")[: limit or None]
    if workers <= 1:
        return [_run_case(agent, c) for c in cases]
    with ThreadPoolExecutor(max_workers=workers) as pool:
        return list(pool.map(lambda c: _run_case(agent, c), cases))


def _percentile(values: list[float], q: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, max(0, round(q * (len(ordered) - 1))))]


def node_latency(traces: list[CaseTrace]) -> list[dict[str, Any]]:
    by_node: dict[str, list[tuple[int, int]]] = {}
    for t in traces:
        for e in t.events:
            if "duration_ms" in e:
                by_node.setdefault(str(e["node"]), []).append((int(e["duration_ms"]), int(e.get("llm_ms", 0))))
    rows = []
    for node, values in by_node.items():
        durations = [d for d, _ in values]
        total, llm = sum(durations), sum(m for _, m in values)
        rows.append({
            "node": node,
            "runs": len(values),
            "p50_ms": _percentile(durations, 0.5),
            "p95_ms": _percentile(durations, 0.95),
            "total_ms": total,
            "llm_share": round(llm / total, 3) if total else 0.0,
        })
    return sorted(rows, key=lambda r: -r["total_ms"])


def build_report(traces: list[CaseTrace]) -> dict[str, Any]:
    summary = summarize([t.diagnosis for t in traces])
    examples: dict[str, list[str]] = {}
    for t in traces:
        if t.diagnosis.reason and t.diagnosis.outcome in {"fallback", "abstain", "error"}:
            examples.setdefault(t.diagnosis.reason, []).append(t.case_id)
    for issue in summary["issues"]:
        issue["cases"] = examples.get(issue["reason"], [])[:8]
        issue["hint"] = FIX_MAP.get(issue["reason"], ("", "", ""))[2]
    return {
        **summary,
        "nodes": node_latency(traces),
        "cases": [
            {
                "id": t.case_id,
                "trace_id": t.trace_id,
                **t.diagnosis.to_dict(),
                "attrs": {k: e[k] for e in t.events for k in KEY_ATTRS if e.get(k) not in (None, "", 0)},
            }
            for t in traces
        ],
    }


def print_trace_report(report: dict[str, Any]) -> None:
    runs = report["runs"] or 1
    print(f"Số lượt: {report['runs']}")
    print("\n1) Kết cục")
    for outcome, n in report["outcomes"].items():
        print(f"   {outcome:10s} {n:4d}  ({n / runs:.0%})")
    print("\n2) Vấn đề cần sửa (xếp theo tần suất)")
    if not report["issues"]:
        print("   (không có lượt fallback/abstain/error)")
    for issue in report["issues"]:
        print(f"   ■ {issue['reason']} × {issue['count']}  — bước `{issue['stage']}`")
        print(f"     sửa ở: {issue['component']}")
        print(f"     {issue['hint']}")
        print(f"     ví dụ: {', '.join(issue['cases'])}")
    if report["warnings"]:
        print("\n   Cảnh báo phụ: " + ", ".join(f"{k} × {v}" for k, v in report["warnings"].items()))
    print("\n3) Thời gian theo node (sắp theo tổng thời gian)")
    print(f"   {'node':14s} {'lượt':>5s} {'p50 ms':>8s} {'p95 ms':>8s} {'% trong LLM':>12s}")
    for row in report["nodes"]:
        print(
            f"   {row['node']:14s} {row['runs']:5d} {row['p50_ms']:8.0f} {row['p95_ms']:8.0f} "
            f"{row['llm_share']:12.0%}"
        )
    bad = [c for c in report["cases"] if c["needs_attention"]]
    if bad:
        print("\n4) Ca có vấn đề")
        for c in bad:
            attrs = " ".join(f"{k}={v}" for k, v in c["attrs"].items())
            print(f"   {c['id']:32s} {c['outcome']:9s} {c['reason'] or '-':22s} {attrs}")
            for w in c["warnings"]:
                print(f"   {'':32s} ⚠ {w}")
