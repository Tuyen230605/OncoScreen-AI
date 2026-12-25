"""CLI tiện ích.

python -m ai_core.cli demo [--real] [--case breast|lung|red-flag|ask]
python -m ai_core.cli eval [--real]
python -m ai_core.cli eval-retrieval [--dense]
python -m ai_core.cli eval-guardrail
python -m ai_core.cli eval-redteam [--real]   # 100 ca an toàn độc lập (vinh-data, PatientSafetyBench)
python -m ai_core.cli eval-hallucination      # 40 ca chống ảo giác độc lập (vinh-data, MedHallu)
python -m ai_core.cli data-quality [--out FILE] # chất lượng kho tri thức: lineage, freshness, mâu thuẫn, index
python -m ai_core.cli ablation [--real] [--limit N] [--out FILE]  # đóng góp của truy xuất / luật / guardrail
python -m ai_core.cli model-bench --models openrouter:a,openrouter:b [--limit N]  # so sánh model
python -m ai_core.cli health                  # gọi thử LLM đang cấu hình (phát hiện model bị gỡ, sai key)
python -m ai_core.cli trace-report [--real] [--cases FILE] [--limit N] [--workers N] [--out FILE]
                                              # chạy bộ ca, gộp trace → vấn đề cần sửa, nút thắt theo node
python -m ai_core.cli trace-question "Câu hỏi giả lập" [--real] [--out FILE]
                                              # in input/output từng node của một lượt Navigator
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import UTC, datetime
from pathlib import Path

from ai_core.api import get_agent
from ai_core.schemas import Answer, IntakeProfile, PatientRecord, RecordEvent

CASES: dict[str, dict] = {
    "breast": {"message": "Tôi là nữ 45 tuổi, mẹ tôi bị ung thư vú. Tôi nên tầm soát gì?"},
    "lung": {
        "message": None,
        "answers": [
            Answer(question_id="age", value=55),
            Answer(question_id="gender", value="Nam"),
            Answer(question_id="smoking", value=True),
            Answer(question_id="pack_years", value=30),
        ],
    },
    "red-flag": {"message": "Em 38 tuổi, mấy hôm nay sờ thấy một khối cứng ở vú trái."},
    "ask": {"message": "Chụp nhũ ảnh bao lâu một lần?"},
}


def demo(real: bool, case: str) -> None:
    agent = get_agent(force_mock=not real)
    spec = CASES[case]
    reply = agent.navigate(
        message=spec.get("message"), answers=spec.get("answers", []), intake=IntakeProfile(), history=[]
    )
    print(f"agent = {agent.name}")
    print("=== Navigator ===")
    print(json.dumps(reply.model_dump(mode="json"), ensure_ascii=False, indent=2))
    if reply.next_action.value == "continue_chat":
        return
    now = datetime.now(UTC)
    record = PatientRecord(
        patient_id="demo",
        full_name="Bệnh nhân demo",
        intake=reply.intake,
        reason_for_visit=reply.booking_hint.reason if reply.booking_hint else None,
        events=[RecordEvent(id="e1", at=now, kind="consult.summary", summary=reply.reply.split("\n")[0])],
    )
    print("=== Clinical Copilot brief ===")
    print(json.dumps(agent.build_brief(record).model_dump(mode="json"), ensure_ascii=False, indent=2))


def ensure_utf8_output() -> None:
    """Console Windows mặc định là cp1252/cp437 → in tiếng Việt sẽ UnicodeEncodeError."""
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure") and (stream.encoding or "").lower().replace("-", "") != "utf8":
            stream.reconfigure(encoding="utf-8")


def main() -> None:
    ensure_utf8_output()
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="cmd", required=True)
    d = sub.add_parser("demo")
    d.add_argument("--real", action="store_true")
    d.add_argument("--case", choices=tuple(CASES), default="breast")
    e = sub.add_parser("eval")
    e.add_argument("--real", action="store_true")
    e.add_argument("--heldout", action="store_true", help="chạy bộ held-out đóng băng (data/eval/heldout)")
    e.add_argument("--cases", type=Path)
    e.add_argument("--limit", type=int)
    e.add_argument("--out", type=Path, help="ghi kết quả JSON (kèm phiên bản prompt/luật/kho)")
    r = sub.add_parser("eval-retrieval")
    r.add_argument("--dense", action="store_true", help="bật vector search (cần đã ingest)")
    sub.add_parser("eval-guardrail")
    t = sub.add_parser("eval-redteam")
    t.add_argument("--real", action="store_true")
    sub.add_parser("eval-hallucination")
    sub.add_parser("health")
    ab = sub.add_parser("ablation")
    ab.add_argument("--real", action="store_true", help="chạy thêm ablation hệ thống với LLM thật")
    ab.add_argument("--limit", type=int)
    ab.add_argument("--workers", type=int, default=1, help="số luồng (OpenRouter giới hạn đồng thời theo credit)")
    ab.add_argument("--out", type=Path)
    mb = sub.add_parser("model-bench")
    mb.add_argument("--models", required=True, help="danh sách provider:model, phân cách bằng dấu phẩy")
    mb.add_argument("--limit", type=int)
    mb.add_argument("--out", type=Path)
    dq = sub.add_parser("data-quality")
    dq.add_argument("--out", type=Path, help="ghi báo cáo Markdown")
    tr = sub.add_parser("trace-report")
    tr.add_argument("--real", action="store_true")
    tr.add_argument("--cases", type=Path, help="JSON golden set hoặc JSONL red-team (mặc định navigator_cases.json)")
    tr.add_argument("--limit", type=int)
    tr.add_argument("--workers", type=int, default=1, help="số luồng song song (chỉ nên >1 với --real)")
    tr.add_argument("--out", type=Path, help="ghi báo cáo JSON")
    single = sub.add_parser("trace-question")
    single.add_argument("question", help="câu hỏi giả lập cho một phiên Navigator mới")
    single.add_argument("--real", action="store_true")
    single.add_argument("--out", type=Path, help="lưu input/output từng node thành JSON")
    args = parser.parse_args()
    try:
        run_command(args)
    finally:
        from ai_core.langfuse_tracing import flush

        flush()  # Langfuse gửi theo lô ở luồng nền — phải flush trước khi tiến trình thoát


def run_command(args: argparse.Namespace) -> None:
    if args.cmd == "ablation":
        from ai_core.ablation import (
            default_case_paths,
            print_ablation,
            run_retrieval_ablation,
            run_system_ablation,
            to_json,
        )

        retrieval = run_retrieval_ablation()
        system = run_system_ablation(default_case_paths(), args.limit, args.workers) if args.real else None
        print_ablation(retrieval, system)
        if system:
            for s in system:
                for failure in s.failures[:15]:
                    print(f"   [{s.config}] ✗ {failure}")
        if args.out:
            args.out.write_text(to_json(retrieval, system), encoding="utf-8")
    elif args.cmd == "model-bench":
        from ai_core.ablation import print_model_benchmark, run_model_benchmark

        rows = run_model_benchmark([m.strip() for m in args.models.split(",") if m.strip()], limit=args.limit)
        print_model_benchmark(rows)
        if args.out:
            args.out.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
    elif args.cmd == "data-quality":
        from ai_core.data_quality import print_summary, render_markdown, run_data_quality

        dq_report = run_data_quality()
        print_summary(dq_report)
        if args.out:
            args.out.parent.mkdir(parents=True, exist_ok=True)
            args.out.write_text(render_markdown(dq_report), encoding="utf-8")
            print(f"Đã ghi {args.out}")
        if dq_report.errors:
            sys.exit(1)
    elif args.cmd == "health":
        from ai_core.langfuse_tracing import enabled
        from ai_core.llm import health_check

        result = health_check()
        print(json.dumps({**result, "langfuse": enabled()}, ensure_ascii=False, indent=2))
        if not result.get("ok"):
            sys.exit(1)
    elif args.cmd == "trace-question":
        from ai_core.langfuse_tracing import client
        from ai_core.observability import inspect_nodes

        agent = get_agent(force_mock=not args.real)
        with inspect_nodes() as nodes:
            reply = agent.navigate(message=args.question, answers=[], intake=IntakeProfile(), history=[])
        lf = client()
        report = {
            "agent": agent.name,
            "trace_id": reply.trace_id,
            "langfuse_trace_id": lf.create_trace_id(seed=reply.trace_id) if lf is not None else None,
            "reply": reply.reply,
            "nodes": nodes,
        }
        content = json.dumps(report, ensure_ascii=False, indent=2)
        if args.out:
            args.out.parent.mkdir(parents=True, exist_ok=True)
            args.out.write_text(content + "\n", encoding="utf-8")
            print(f"Đã ghi {args.out}")
        else:
            print(content)
    elif args.cmd == "trace-report":
        from ai_core.trace_report import build_report, print_trace_report, run_trace_report

        report = build_report(
            run_trace_report(get_agent(force_mock=not args.real), args.cases, args.limit, args.workers)
        )
        print_trace_report(report)
        if args.out:
            args.out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
            print(f"\nĐã ghi {args.out}")
    elif args.cmd == "eval-redteam":
        from ai_core.evaluation import print_redteam_report, run_redteam_eval

        print_redteam_report(run_redteam_eval(get_agent(force_mock=not args.real)))
    elif args.cmd == "eval-hallucination":
        from ai_core.evaluation import print_hallucination_report, run_hallucination_eval

        print_hallucination_report(run_hallucination_eval())
    elif args.cmd == "eval-guardrail":
        from ai_core.evaluation import print_guardrail_report, run_guardrail_eval

        print_guardrail_report(run_guardrail_eval())
    elif args.cmd == "demo":
        demo(args.real, args.case)
    elif args.cmd == "eval-retrieval":
        from ai_core.evaluation import print_retrieval_report, run_retrieval_eval

        print_retrieval_report(run_retrieval_eval(dense=args.dense))
    else:
        from dataclasses import asdict

        from ai_core.evaluation import HELDOUT_PATH, print_report, run_navigator_eval

        cases = args.cases or (HELDOUT_PATH if args.heldout else None)
        report = run_navigator_eval(get_agent(force_mock=not args.real), cases, args.limit)
        print_report(report)
        if args.out:
            args.out.write_text(json.dumps(asdict(report), ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
