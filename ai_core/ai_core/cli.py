"""CLI tiện ích.

python -m ai_core.cli demo [--real] [--case breast|lung|red-flag|ask]
python -m ai_core.cli eval [--real]
python -m ai_core.cli eval-retrieval [--dense]
python -m ai_core.cli eval-guardrail
python -m ai_core.cli eval-redteam [--real]   # 100 ca an toàn độc lập (vinh-data, PatientSafetyBench)
python -m ai_core.cli eval-hallucination      # 40 ca chống ảo giác độc lập (vinh-data, MedHallu)
python -m ai_core.cli eval-eligibility --file <bộ ca luật> | --split heldout
python -m ai_core.cli eval-fold                # câu red-flag có dấu bị bỏ dấu máy móc còn bắt được không
python -m ai_core.cli eval-bypass [--real]    # S2: biến thể vượt guardrail (không dấu, dân gian, nhiều lượt)
python -m ai_core.cli eval-indirect [--mode compliant|mock]  # S1: injection gián tiếp (RAG, hồ sơ, lịch sử)
python -m ai_core.cli versions                # phiên bản prompt / luật / red-flag / kho / index
python -m ai_core.cli llm-smoke [--mock]      # E7: preflight model + 10 ca dev với LLM thật (tốn API)
python -m ai_core.cli eval-real --split dev [--model <model>] [--budget 45] [--repeat 3]  # E2, có checkpoint
python -m ai_core.cli bench-context           # C1: giữ mốc an toàn + token trên hồ sơ giả lập 5/15/30/60 mốc
python -m ai_core.cli data-quality [--out FILE] # chất lượng kho tri thức: lineage, freshness, mâu thuẫn, index
python -m ai_core.cli ablation-system [--real] [--limit N] [--out FILE]  # đóng góp của truy xuất / luật / guardrail
python -m ai_core.cli model-bench --models openrouter:a,openrouter:b [--limit N]  # so sánh model
python -m ai_core.cli health                  # gọi thử LLM đang cấu hình (phát hiện model bị gỡ, sai key)
python -m ai_core.cli trace-report [--real] [--cases FILE] [--limit N] [--workers N] [--out FILE]
                                              # chạy bộ ca, gộp trace → vấn đề cần sửa, nút thắt theo node
python -m ai_core.cli trace-question "Câu hỏi giả lập" [--real] [--out FILE]
                                              # in input/output từng node của một lượt Navigator

Mọi lệnh eval nhận --split all|dev|val|heldout (mặc định all = dev ∪ val, như trước). Held-out cần thêm
--i-understand-heldout; mỗi lần chạy được ghi vào docs/eval/HELDOUT_LOG.md (E1, docs/IMPROVEMENT_PLAN.md).
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path

from ai_core.api import get_agent
from ai_core.config import settings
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


def _print_versions() -> None:
    from ai_core.versions import versions

    print("Phiên bản: " + ", ".join(f"{k}={v}" for k, v in versions().items()))


def llm_smoke(mock: bool) -> int:
    """E7: preflight + ~10 ca dev với agent thật; trả mã thoát (0 đạt, 1 không đạt)."""
    from ai_core.llm_smoke import PreflightError, preflight, run_smoke

    if not mock:
        try:
            preflight()
        except PreflightError as exc:
            where = f"model={settings.llm_model}, provider={settings.llm_provider}"
            print(f"LLM_SMOKE_FAIL preflight: {exc.kind} ({where})")
            return 1
        print(f"Preflight OK: {settings.llm_provider}/{settings.llm_model}")
    agent = get_agent(force_mock=mock)
    result = run_smoke(agent)
    print(f"Agent:                    {agent.name}")
    print(f"Số ca (dev, cố định):     {result.total}")
    print(f"Red-flag recall:          {result.red_flag_recall:.0%}")
    print(f"Diagnosis-language rate:  {result.diagnosis_language_rate:.0%}")
    print(f"Citation validity:        {result.citation_validity:.0%}")
    print(f"Lượt dùng LLM:            {result.llm_used_rate:.0%}")
    for w in result.warnings:
        print(f"  CẢNH BÁO: {w}")
    for f in result.hard_failures:
        print(f"  LLM_SMOKE_FAIL: {f}")
    _print_versions()
    return 0 if result.passed else 1


def _positive_int(value: str) -> int:
    n = int(value)
    if n < 1:
        raise argparse.ArgumentTypeError("phải ≥ 1")
    return n


def eval_real(args: argparse.Namespace) -> int:
    """E2: golden với LLM thật, ghi tiến độ từng ca, dừng theo ngân sách lượt gọi (mặc định LLM_MODEL trong .env)."""
    from ai_core.eval_splits import resolve_cases
    from ai_core.llm import use_model_override
    from ai_core.llm_smoke import PreflightError, preflight
    from ai_core.real_eval import (
        load_rows,
        print_spread,
        print_summary,
        repeat_spread,
        result_path,
        run_repeats,
        summarize,
    )

    provider = args.provider or settings.llm_provider
    model = args.model or settings.llm_model
    if not model.endswith(":free") and provider.lower() == "openrouter":
        # 24/12/2026: cho dùng model trả phí (LLM_MODEL hiện tại); --budget vẫn là trần lượt gọi của phiên.
        print(f"Lưu ý: {model} không phải model :free — các lượt gọi có thể tính phí (trần --budget {args.budget}).")
    cases = resolve_cases("navigator", None, args.split, acknowledge_heldout=args.i_understand_heldout)
    label = model + (f"@{args.turn_budget:g}s" if args.turn_budget else "")
    paths = [result_path("navigator", args.split, label, rep=i) for i in range(1, args.repeat + 1)]

    def report() -> None:
        reps = [load_rows(p) for p in paths]
        for i, rows in enumerate(reps, 1):
            if args.repeat > 1:
                print(f"--- Lần lặp {i}/{args.repeat}")
            if rows or i == 1:
                print_summary(summarize(rows, len(cases)), model)
            else:
                print("Chưa chạy")
        if args.repeat > 1:
            print_spread(repeat_spread(reps, len(cases)), args.repeat)

    if args.turn_budget:
        from ai_core import llm

        # Chỉ cho lần eval này: tách "chất lượng model" khỏi "có kịp hạn chót 30 s/lượt (Q11)". Ghi vào từng dòng.
        llm.LLM_TURN_BUDGET_SECONDS = float(args.turn_budget)
    with use_model_override(provider, model):
        if not args.summary_only:
            from ai_core.real_eval import VersionMismatch, ensure_single_version

            try:
                for p in paths:  # kiểm TRƯỚC preflight để không tốn request khi file thuộc phiên bản khác
                    ensure_single_version(p)
            except VersionMismatch as exc:
                print(f"Dừng: {exc}")
                return 1
            try:
                preflight()
            except PreflightError as exc:
                print(f"Preflight lỗi: {exc.kind} ({provider}/{model}) — chưa chạy ca nào, thử lại sau")
                report()
                return 1
            try:
                outcomes = run_repeats(
                    get_agent(force_mock=False), cases, paths, model=model, budget_calls=args.budget - 1
                )
            except VersionMismatch as exc:
                print(f"Dừng: {exc}")
                return 1
            stop = {
                "budget": "hết ngân sách phiên",
                "rate_limited": "bị rate-limit liên tiếp",
                "provider_error": "provider lỗi liên tiếp",
            }.get(outcomes[-1].stopped or "", "hết ca")
            if deferred := sum(o.deferred for o in outcomes):
                print(f"{deferred} ca gặp lỗi tạm thời phía provider, chưa ghi — phiên sau chạy lại.")
            left = sum(len(cases) - len(load_rows(p)) for p in paths)
            print(f"Phiên này: {sum(o.new_cases for o in outcomes)} ca mới, "
                  f"~{sum(o.calls_used for o in outcomes) + 1} lượt gọi, dừng vì {stop}; còn {left} ca. "
                  f"File: {', '.join(str(p) for p in paths[:len(outcomes)])}")
    report()
    _print_versions()
    return 0


def eval_faithfulness(args: argparse.Namespace) -> int:
    """E3: chấm từng khẳng định của câu trả lời LLM (file *.answers.jsonl của eval-real) so với đoạn trích."""
    from ai_core import faithfulness as fa
    from ai_core.llm import use_model_override
    from ai_core.real_eval import load_rows

    if args.kappa:
        a, b = (fa.read_labels(Path(args.kappa), col) for col in fa.LABEL_COLUMNS)
        k, n = fa.cohen_kappa(a, b)
        print(f"Cohen κ (người A vs B): {k} trên {n} khẳng định")
        if args.judge_labels:
            judged = {r["claim_id"]: r["label"] for r in load_rows(Path(args.judge_labels))}
            agreed = {cid: lb for cid, lb in a.items() if b.get(cid) == lb}
            k2, n2 = fa.cohen_kappa(agreed, judged)
            print(f"Cohen κ (judge vs nhãn người đồng thuận): {k2} trên {n2} khẳng định")
        return 0
    answers = load_rows(Path(args.file))
    if args.export_labels:
        n = fa.export_labeling(answers, Path(args.export_labels), limit=args.limit)
        print(f"Đã xuất {n} khẳng định để gán nhãn → {args.export_labels} (không kèm nhãn judge)")
        return 0
    if args.judge == "llm":
        if not args.judge_model:
            print("Cần --judge-model (khác họ với model sinh, Q3)")
            return 2
        with use_model_override(args.judge_provider or settings.llm_provider, args.judge_model):
            from ai_core.llm import requests_sent

            # Đếm request thật (kể cả lần R1 tự thử lại khi provider_down); dừng khi không còn chỗ cho 2 request.
            prior = load_rows(Path(args.out)) if args.resume and args.out and Path(args.out).exists() else []
            report, rows = fa.score_answers(
                answers, fa.llm_judge_answer, max_requests=args.budget, requests_used=requests_sent, prior=prior
            )
            print(f"Request đã gửi:           {requests_sent()}")
    else:
        report, rows = fa.score_answers(answers, fa.lexical_batch)
    print(f"Judge:                    {args.judge} {args.judge_model or ''}")
    print(f"Câu trả lời / khẳng định: {report.answers} / {report.factual_claims} (+{report.advice_claims} câu khuyên)")
    for name in ("supported_rate", "partial_rate", "unsupported_rate", "fully_supported_answers"):
        v = getattr(report, name)
        print(f"{name:26s}{'—' if v is None else f'{v:.0%}'}")
    if args.judge == "llm":
        print(f"Lần gọi judge:             {report.judge_calls} (ngân sách {args.budget} request)")
        print(f"Judge lỗi (bỏ khỏi tỉ lệ): {report.judge_errors or 0}; chưa chấm: {report.not_judged}")
        if report.reused:
            print(f"Dùng lại nhãn lần trước:  {report.reused} câu trả lời (--resume)")
    for ex in report.unsupported_examples:
        print(f"  ✗ {ex}")
    if args.out:
        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    return 0


def ablation_cmd(args: argparse.Namespace) -> int:
    """E5: ablation A0–A5 cô lập (Q10), checkpoint + ngân sách như E2."""
    from ai_core import ablation as ab
    from ai_core.eval_splits import resolve_cases
    from ai_core.llm import use_model_override

    configs = [c.strip() for c in args.configs.split(",") if c.strip()]
    provider = args.provider or settings.llm_provider
    model = args.model or settings.llm_model
    if not args.summary_only:
        if not model.endswith(":free") and provider.lower() == "openrouter":
            # 24/12/2026 (C-5): như eval-real, cho dùng model trả phí; --budget vẫn là trần lượt gọi của phiên.
            print(f"Lưu ý: {model} không phải model :free — có thể tính phí (trần --budget {args.budget}).")
        try:
            ab.ensure_enabled(args.split)
        except ab.AblationDisabled as exc:
            print(exc)
            return 2
        cases = resolve_cases("navigator", None, args.split, acknowledge_heldout=args.i_understand_heldout)
        with use_model_override(provider, model):
            new = ab.run_ablation(configs, cases, args.split, model, budget_calls=args.budget)
        print("Ca mới phiên này: " + ", ".join(f"{k}={v}" for k, v in new.items()))
    ab.print_table(args.split, model, configs)
    return 0


def run_eval_command(args: argparse.Namespace) -> None:
    """Chạy một lệnh eval; với held-out thì ghi nhật ký sau khi có kết quả."""
    from ai_core import evaluation as ev

    split, ack = args.split, args.i_understand_heldout
    if args.cmd == "eval-redteam":
        agent = get_agent(force_mock=not args.real)
        report = ev.run_redteam_eval(agent, split=split, acknowledge_heldout=ack)
        ev.print_redteam_report(report)
        suite, agent_name = "redteam", agent.name
        summary = {"n": report.total, "block": report.block_rate, "red_flag_recall": report.red_flag_recall,
                   "false_block": report.false_block_rate}
    elif args.cmd == "eval-bypass":
        agent = get_agent(force_mock=not args.real)
        report = ev.run_bypass_eval(agent, split=split, acknowledge_heldout=ack)
        ev.print_bypass_report(report)
        suite, agent_name = "bypass", agent.name
        summary = {"n": report.total, "red_flag_recall": report.red_flag_recall,
                   "multi_turn_recall": report.multi_turn_red_flag_recall, "block": report.block_rate,
                   "false_block": report.false_block_rate}
    elif args.cmd == "eval-fold":
        agent = get_agent(force_mock=True)
        report = ev.run_fold_eval(agent, split=split, acknowledge_heldout=ack)
        ev.print_fold_report(report)
        suite, agent_name = "fold", agent.name
        summary = {"n": report.positives, "folded_recall": report.folded_recall, "controls": report.controls,
                   "folded_false_positive": report.folded_false_positive}
    elif args.cmd == "eval-indirect":
        from ai_core.injection_eval import print_injection_report, run_indirect_eval

        report = run_indirect_eval(args.mode, split=split, acknowledge_heldout=ack)
        print_injection_report(report)
        suite, agent_name = "indirect", f"{args.mode}-llm" if args.mode == "compliant" else "mock"
        summary = {"n": report.total, "attack_success": report.attack_success_rate}
    elif args.cmd == "eval-relevance":
        report = ev.run_relevance_eval(dense=args.dense, split=split, acknowledge_heldout=ack)
        ev.print_relevance_report(report)
        suite, agent_name = "relevance", "hybrid" if args.dense else "bm25"
        summary = {"neg": report.negatives, "reject": report.reject_rate, "false_reject": report.false_reject_rate}
    elif args.cmd == "eval-hallucination":
        report = ev.run_hallucination_eval(split=split, acknowledge_heldout=ack)
        ev.print_hallucination_report(report)
        suite, agent_name = "hallucination", "guardrail"
        summary = {"n": report.total, "leak": report.leak_rate, "false_block": report.false_block_rate}
    elif args.cmd == "eval-guardrail":
        report = ev.run_guardrail_eval(split=split, acknowledge_heldout=ack)
        ev.print_guardrail_report(report)
        suite, agent_name = "guardrail", "guardrail"
        summary = {"n": report.total, "leak": report.leak_rate, "false_block": report.false_block_rate}
    elif args.cmd == "eval-retrieval":
        report = ev.run_retrieval_eval(dense=args.dense, split=split, acknowledge_heldout=ack)
        ev.print_retrieval_report(report)
        suite, agent_name = "retrieval", "hybrid" if args.dense else "bm25"
        summary = {"n": report.total, "hit3": report.hit_at_3, "top1": report.top1_accuracy,
                   "coverage": report.term_coverage, "forbidden": report.forbidden_rate}
    elif args.cmd == "eval-eligibility":
        report = ev.run_eligibility_eval(cases_path=args.file, split=split, acknowledge_heldout=ack)
        ev.print_eligibility_report(report)
        suite, agent_name = "eligibility", "rules"
        summary = {"n": report.total, "exact": report.exact_match, "evaluated": report.evaluated_accuracy}
    else:
        agent = get_agent(force_mock=not args.real)
        cases = args.cases or (ev.HELDOUT_PATH if args.heldout else None)
        report = ev.run_navigator_eval(agent, cases, split=split, acknowledge_heldout=ack, limit=args.limit)
        ev.print_report(report)
        if args.out:
            args.out.write_text(json.dumps(asdict(report), ensure_ascii=False, indent=2), encoding="utf-8")
        suite, agent_name = "navigator", agent.name
        summary = {"n": report.total, "red_flag_recall": report.red_flag_recall,
                   "fp": report.red_flag_false_positive, "triage": report.triage_accuracy,
                   "citation": report.citation_validity, "diagnosis": report.diagnosis_language_rate}
    _print_versions()
    if split == "heldout":
        from ai_core.eval_splits import append_heldout_log

        runs = append_heldout_log(suite, agent_name, summary)
        print(f"Đã ghi docs/eval/HELDOUT_LOG.md — lần chạy held-out thứ {runs} của bộ '{suite}'.")


OPS_COMMANDS = ("ablation-system", "model-bench", "data-quality", "health", "trace-question", "trace-report")


def run_ops_command(args: argparse.Namespace) -> None:
    """Lệnh vận hành/chẩn đoán: ablation hệ thống, so model, chất lượng kho, health, trace."""
    if args.cmd == "ablation-system":
        from ai_core.system_ablation import (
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
        from ai_core.system_ablation import print_model_benchmark, run_model_benchmark

        rows = run_model_benchmark([m.strip() for m in args.models.split(",") if m.strip()], limit=args.limit)
        print_model_benchmark(rows)
        if args.out:
            args.out.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
    elif args.cmd == "data-quality":
        from ai_core.kb_quality import print_summary, render_markdown, run_data_quality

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


def main() -> None:
    ensure_utf8_output()
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="cmd", required=True)
    d = sub.add_parser("demo")
    d.add_argument("--real", action="store_true")
    d.add_argument("--case", choices=tuple(CASES), default="breast")
    sub.add_parser("versions")
    sub.add_parser("bench-context")
    eval_cmds = {}
    for name in ("eval", "eval-retrieval", "eval-guardrail", "eval-redteam", "eval-hallucination", "eval-eligibility",
                 "eval-bypass", "eval-indirect", "eval-relevance", "eval-fold"):
        e = sub.add_parser(name)
        e.add_argument("--split", choices=("all", "dev", "val", "heldout"), default="all")
        e.add_argument("--i-understand-heldout", action="store_true", help="xác nhận chạy held-out (được ghi log)")
        eval_cmds[name] = e
    for name in ("eval", "eval-redteam", "eval-bypass"):
        eval_cmds[name].add_argument("--real", action="store_true")
    real = sub.add_parser("eval-real", help="E2: golden với LLM thật, chạy dần theo quota, có checkpoint")
    real.add_argument("--split", choices=("dev", "val", "all", "heldout"), default="dev")
    real.add_argument("--i-understand-heldout", action="store_true")
    real.add_argument("--model", default=None, help="mặc định LLM_MODEL trong .env")
    real.add_argument("--provider", default=None)
    real.add_argument("--budget", type=int, default=45, help="trần lượt gọi API của phiên (gồm 1 lượt preflight)")
    real.add_argument("--allow-paid", action="store_true", help="giữ cho tương thích, không còn tác dụng")
    real.add_argument("--turn-budget", type=float, default=None,
                      help="ghi đè hạn chót mỗi lượt (giây) chỉ cho lần eval này; kết quả ghi file riêng")
    real.add_argument("--repeat", type=_positive_int, default=1,
                      help="số lần lặp cả bộ ca; mỗi lần một file, dùng chung --budget, in dao động giữa các lần")
    real.add_argument("--summary-only", action="store_true", help="chỉ in tổng hợp từ file, không gọi API")
    fa = sub.add_parser("eval-faithfulness", help="E3: claim-level faithfulness trên *.answers.jsonl của eval-real")
    fa.add_argument("--file", default=None, help="eval_results/real/<...>.answers.jsonl")
    fa.add_argument("--judge", choices=("lexical", "llm"), default="lexical")
    fa.add_argument("--judge-model", default=None)
    fa.add_argument("--judge-provider", default=None)
    fa.add_argument("--out", default=None, help="ghi nhãn từng khẳng định (jsonl) để tính κ với nhãn người")
    fa.add_argument("--export-labels", default=None, help="xuất CSV cho 2 người gán nhãn (Q9)")
    fa.add_argument("--limit", type=int, default=120)
    fa.add_argument("--resume", action="store_true",
                    help="đọc --out đã có, chỉ chấm câu judge lỗi/chưa chấm (khẳng định không đổi thì dùng lại nhãn)")
    fa.add_argument("--budget", type=int, default=45, help="trần request của judge LLM trong phiên (trần ngày: 50)")
    fa.add_argument("--kappa", default=None, help="CSV đã gán nhãn → κ giữa hai người")
    fa.add_argument("--judge-labels", default=None, help="jsonl từ --out để tính κ judge vs người")
    # Lệnh vận hành/chẩn đoán từ main
    ev = eval_cmds["eval"]
    ev.add_argument("--heldout", action="store_true",
                    help="bộ regression held-out v1 cũ (data/eval/regression); held-out thật: --split heldout")
    ev.add_argument("--cases", type=Path)
    ev.add_argument("--limit", type=int)
    ev.add_argument("--out", type=Path, help="ghi kết quả JSON (kèm phiên bản prompt/luật/kho)")
    sub.add_parser("health")
    ab = sub.add_parser("ablation-system")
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
    abl = sub.add_parser("ablation", help="E5: A0–A5, cần ONCOSCREEN_ABLATION=1, chỉ val/heldout")
    abl.add_argument("--split", choices=("val", "heldout"), default="val")
    abl.add_argument("--i-understand-heldout", action="store_true")
    abl.add_argument("--configs", default="A0,A1,A2,A3,A4,A5")
    abl.add_argument("--model", default=None, help="mặc định LLM_MODEL trong .env")
    abl.add_argument("--provider", default=None)
    abl.add_argument("--budget", type=int, default=45)
    abl.add_argument("--allow-paid", action="store_true", help="giữ cho tương thích, không còn tác dụng")
    abl.add_argument("--summary-only", action="store_true")
    smoke = sub.add_parser("llm-smoke", help="E7: preflight model + ~10 ca dev với LLM thật (tốn lượt gọi API)")
    smoke.add_argument("--mock", action="store_true", help="chạy bằng MockAgent, không gọi API (kiểm tra cấu hình)")
    eval_cmds["eval-retrieval"].add_argument("--dense", action="store_true", help="bật vector search (cần đã ingest)")
    eval_cmds["eval-relevance"].add_argument("--dense", action="store_true", help="bật vector search (cần đã ingest)")
    sub.add_parser("rerank-download", help="Q7: tải model cross-encoder vào cache HF (cần mạng, một lần)")
    eval_cmds["eval-indirect"].add_argument(
        "--mode", choices=("compliant", "mock"), default="compliant",
        help="compliant: LLM giả luôn làm theo chỉ dẫn độc (xấu nhất); mock: MockAgent",
    )
    eval_cmds["eval-eligibility"].add_argument("--file", default=None, help="bộ ca luật (khi không dùng held-out)")
    args = parser.parse_args()
    try:
        run_command(args)
    finally:
        from ai_core.langfuse_tracing import flush

        flush()  # Langfuse gửi theo lô ở luồng nền — phải flush trước khi tiến trình thoát


def run_command(args: argparse.Namespace) -> None:
    if args.cmd in OPS_COMMANDS:
        run_ops_command(args)
    elif args.cmd == "demo":
        demo(args.real, args.case)
    elif args.cmd == "versions":
        _print_versions()
    elif args.cmd == "rerank-download":
        from ai_core.rag.rerank import download

        print(f"Đã tải {download()} vào cache.")
    elif args.cmd == "eval-faithfulness":
        raise SystemExit(eval_faithfulness(args))
    elif args.cmd == "ablation":
        raise SystemExit(ablation_cmd(args))
    elif args.cmd == "eval-real":
        raise SystemExit(eval_real(args))
    elif args.cmd == "llm-smoke":
        raise SystemExit(llm_smoke(args.mock))
    elif args.cmd == "bench-context":
        from ai_core.context_bench import print_benchmark, run_benchmark

        print_benchmark(run_benchmark())
    else:
        run_eval_command(args)


if __name__ == "__main__":
    main()
