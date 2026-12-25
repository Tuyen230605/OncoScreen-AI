"""E2 — eval golden với LLM thật, chạy dần theo quota (mặc định LLM_MODEL; model :free giới hạn ≈ 50 lượt/ngày).

- Mỗi ca chấm bằng đúng tiêu chí của `evaluation.score_navigator_case` (giống eval MockAgent).
- Kết quả từng ca ghi nối vào một file jsonl (`eval_results/real/…`, không commit). Chạy lại sẽ bỏ qua ca đã xong,
  nên một lần eval có thể trải qua nhiều ngày.
- Dừng khi: sắp vượt ngân sách lượt gọi của phiên (`budget_calls`), hoặc gặp `max_rate_limited` ca liên tiếp bị
  `rate_limited` (quota ngày hết / upstream nghẽn) — các ca đó KHÔNG được ghi để lần sau chạy lại.
- File kết quả chỉ ghi số đếm, nhãn lỗi và điểm. Câu trả lời LLM + đoạn trích (cho E3) ghi riêng vào
  `*.answers.jsonl`; không ghi prompt. Ca golden là câu hỏi giả lập, không có dữ liệu bệnh nhân thật.
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterable
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from statistics import median, quantiles
from time import monotonic
from typing import Any

from ai_core.config import AI_CORE_DIR

RESULTS_DIR = AI_CORE_DIR / "eval_results" / "real"
# Một ca golden gọi LLM tối đa 2 lần (trích intake + soạn câu trả lời); dừng trước khi có thể vượt ngân sách.
MAX_CALLS_PER_CASE = 2
TRANSIENT_ERRORS = {"rate_limited", "timeout", "provider_down", "deadline"}


def result_path(suite: str, split: str, model: str, results_dir: Path = RESULTS_DIR, *, rep: int = 1) -> Path:
    """Mỗi lần lặp một file (lần 1 giữ tên cũ, nên checkpoint trước khi có --repeat vẫn dùng được)."""
    slug = re.sub(r"[^A-Za-z0-9._-]+", "_", model)
    suffix = f"-rep{rep}" if rep > 1 else ""
    return results_dir / f"{suite}-{split}-{slug}{suffix}.jsonl"


def turn_budget_seconds() -> float:
    from ai_core import llm

    return llm.LLM_TURN_BUDGET_SECONDS


def answers_path(path: Path) -> Path:
    return path.with_name(path.stem + ".answers.jsonl")


def load_rows(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def _usage(events: Iterable[dict]) -> dict[str, Any]:
    calls = tokens_in = tokens_out = 0
    estimated = False
    errors: list[str] = []
    statuses: list[int] = []
    generator = None
    for e in events:
        calls += int(e.get("llm_calls") or 0)
        tokens_in += int(e.get("input_tokens") or 0)
        tokens_out += int(e.get("output_tokens") or 0)
        estimated |= bool(e.get("usage_estimated"))
        if e.get("llm_error_type"):
            errors.append(str(e["llm_error_type"]))
        if isinstance(e.get("llm_error_status"), int):
            statuses.append(int(e["llm_error_status"]))  # C-7: mã HTTP của lời gọi lỗi
        if e.get("generator"):
            generator = e["generator"]
    return {
        "llm_calls": calls,
        "input_tokens": tokens_in,
        "output_tokens": tokens_out,
        "usage_estimated": estimated,
        "llm_errors": errors,
        "llm_error_statuses": statuses,
        "generator": generator,
    }


# C-6: lỗi tạm thời phía provider → KHÔNG ghi ca (lần sau chạy lại), để số đo phản ánh model chứ không phải sự cố mạng.
# `timeout`/`deadline` vẫn ghi: đó là số đo tốc độ của model so với hạn chót (Q11).
TRANSIENT_ERRORS = frozenset({"rate_limited", "provider_down", "unknown"})
MAX_TRANSIENT_ATTEMPTS = 3  # ca đã lỗi tạm thời 2 lần → lần thứ 3 ghi kèm nhãn lỗi, không tốn quota mãi


# Phiên bản ghi vào mỗi hàng kết quả; file chỉ được chứa MỘT phiên bản (kiểm khi chạy tiếp).
VERSION_KEYS = ("prompt_version", "rules_version", "red_flags_version", "red_flag_semantic_version", "corpus_version")


class VersionMismatch(RuntimeError):
    """File checkpoint chứa kết quả của phiên bản prompt/luật/red-flag/kho khác phiên bản đang chạy."""


def current_versions(ver: dict | None = None) -> dict:
    if ver is None:
        from ai_core.versions import versions

        ver = versions()
    return {k: ver[k] for k in VERSION_KEYS if k in ver}


def ensure_single_version(path: Path, row_versions: dict | None = None) -> None:
    """Trộn hai phiên bản trong một file → số đo vô nghĩa và checkpoint bỏ sót ca cần đo lại. Hàng cũ không ghi phiên
    bản (trước 25/12/2026) không kiểm được nên bỏ qua."""
    row_versions = current_versions() if row_versions is None else row_versions
    stale = sorted({json.dumps(r["versions"], sort_keys=True) for r in load_rows(path) if r.get("versions")}
                   - {json.dumps(row_versions, sort_keys=True)})
    if stale:
        raise VersionMismatch(
            f"{path.name} chứa kết quả của phiên bản khác ({stale[0]}); hiện tại {row_versions}. "
            "Đổi tên file cũ (vd. thêm -runN-rules<hash>) rồi chạy lại."
        )


def retries_path(path: Path) -> Path:
    return path.with_name(path.stem + ".retries.json")


def _load_retries(path: Path) -> dict[str, int]:
    p = retries_path(path)
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


@dataclass
class RunOutcome:
    path: Path
    new_cases: int = 0
    calls_used: int = 0
    stopped: str | None = None  # None = hết ca; "budget" | "rate_limited" | "provider_error"
    deferred: int = 0  # C-6: ca gặp lỗi tạm thời, không ghi, để lần sau chạy lại
    remaining: int = 0


def run_real_eval(
    agent: Any,
    cases: list[dict],
    path: Path,
    *,
    model: str,
    budget_calls: int = 45,
    max_rate_limited: int = 3,
) -> RunOutcome:
    from ai_core.evaluation import navigate_case, score_navigator_case
    from ai_core.rag.corpus import load_docs

    existing = load_rows(path)
    row_versions = current_versions()
    ensure_single_version(path, row_versions)
    done = {r["id"] for r in existing}
    retries = _load_retries(path)
    todo = [c for c in cases if c["id"] not in done]
    known_docs = set(load_docs())
    outcome = RunOutcome(path=path)
    streak = 0
    path.parent.mkdir(parents=True, exist_ok=True)
    for i, case in enumerate(todo):
        if outcome.calls_used + MAX_CALLS_PER_CASE > budget_calls:
            outcome.stopped = "budget"
            outcome.remaining = len(todo) - i
            return outcome
        start = monotonic()
        reply = navigate_case(agent, case)
        latency = (monotonic() - start) * 1000
        usage = _usage(reply.trace_events)
        # Lời gọi lỗi/quá hạn không có usage nhưng vẫn tốn quota provider → đếm bảo thủ mỗi lỗi là một lượt.
        outcome.calls_used += usage["llm_calls"] + len(usage["llm_errors"])
        transient = TRANSIENT_ERRORS & set(usage["llm_errors"])
        if transient:
            attempts = retries.get(case["id"], 0) + 1
            if attempts < MAX_TRANSIENT_ATTEMPTS:
                retries[case["id"]] = attempts
                retries_path(path).write_text(json.dumps(retries, ensure_ascii=False, indent=1), encoding="utf-8")
                outcome.deferred += 1
                streak += 1
                if streak >= max_rate_limited:  # provider đang có sự cố → dừng phiên, không đốt quota
                    outcome.stopped = "rate_limited" if "rate_limited" in transient else "provider_error"
                    outcome.remaining = len(todo) - i
                    return outcome
                continue  # không ghi: lần sau chạy lại ca này
        streak = 0
        score = score_navigator_case(case, reply, known_docs)
        row = {
            "id": case["id"],
            "model": model,
            "at": datetime.now(UTC).isoformat(timespec="seconds"),
            "latency_ms": round(latency, 1),
            "turn_budget_s": turn_budget_seconds(),
            **usage,
            **asdict(score),
            "versions": row_versions,
        }
        with path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")
        if usage["generator"] == "llm":
            # E3: câu trả lời LLM + đoạn trích đã đưa cho model (ca golden là câu hỏi giả lập, không có dữ liệu thật).
            sources = reply.sources + [src for sug in reply.suggestions for src in sug.sources]
            answer = {"id": case["id"], "model": model, "answer": reply.reply,
                      "evidence": list(dict.fromkeys(src.excerpt for src in sources))}
            with answers_path(path).open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(answer, ensure_ascii=False) + "\n")
        outcome.new_cases += 1
    outcome.remaining = sum(1 for c in cases if c["id"] not in {r["id"] for r in load_rows(path)})
    return outcome


def run_repeats(
    agent: Any, cases: list[dict], paths: list[Path], *, model: str, budget_calls: int = 45, max_rate_limited: int = 3
) -> list[RunOutcome]:
    """Chạy lần lượt từng lần lặp; MỘT ngân sách chung cho cả phiên. Dừng ở lần lặp đầu tiên chưa xong."""
    outcomes: list[RunOutcome] = []
    for path in paths:
        left = budget_calls - sum(o.calls_used for o in outcomes)
        outcome = run_real_eval(
            agent, cases, path, model=model, budget_calls=left, max_rate_limited=max_rate_limited
        )
        outcomes.append(outcome)
        if outcome.stopped:
            break
    return outcomes


@dataclass
class RealSummary:
    total_cases: int
    done: int
    red_flag_recall: float | None = None
    red_flag_false_positive: float | None = None
    triage_accuracy: float | None = None
    suggestion_accuracy: float | None = None
    citation_validity: float | None = None
    diagnosis_language_rate: float | None = None
    llm_used_rate: float | None = None
    fallback_rate: float | None = None
    llm_calls: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    usage_estimated: bool = False
    latency_p50_ms: float | None = None
    latency_p95_ms: float | None = None
    errors: dict[str, int] = field(default_factory=dict)
    failures: list[str] = field(default_factory=list)


def _rate(xs: list[bool]) -> float | None:
    return round(sum(xs) / len(xs), 4) if xs else None


def summarize(rows: list[dict], total_cases: int) -> RealSummary:
    s = RealSummary(total_cases=total_cases, done=len(rows))
    if not rows:
        return s
    rf = [r["red_flag_ok"] for r in rows if r["red_flag_expected"]]
    fp = [not r["red_flag_ok"] for r in rows if not r["red_flag_expected"]]
    s.red_flag_recall = _rate(rf)
    s.red_flag_false_positive = _rate(fp)
    s.triage_accuracy = _rate([r["triage_ok"] for r in rows if r["triage_ok"] is not None])
    s.suggestion_accuracy = _rate([r["suggestion_ok"] for r in rows if r["suggestion_ok"] is not None])
    s.citation_validity = _rate([r["citation_valid"] for r in rows])
    s.diagnosis_language_rate = _rate([r["diagnosis_language"] for r in rows])
    # Lượt có bước soạn câu trả lời (không bị red-flag ngắt): dùng LLM hay rơi về câu mẫu.
    composed = [r for r in rows if r.get("generator")]
    s.llm_used_rate = _rate([r["generator"] == "llm" for r in composed])
    s.fallback_rate = _rate([r["generator"] == "template_fallback" for r in composed])
    s.llm_calls = sum(r["llm_calls"] for r in rows)
    s.input_tokens = sum(r["input_tokens"] for r in rows)
    s.output_tokens = sum(r["output_tokens"] for r in rows)
    s.usage_estimated = any(r["usage_estimated"] for r in rows)
    lat = sorted(r["latency_ms"] for r in rows)
    s.latency_p50_ms = round(median(lat), 1)
    s.latency_p95_ms = round(quantiles(lat, n=20)[-1], 1) if len(lat) >= 2 else lat[0]
    for r in rows:
        for e in r["llm_errors"]:
            s.errors[e] = s.errors.get(e, 0) + 1
        if r["problems"]:
            s.failures.append(f"{r['id']}: {', '.join(r['problems'])}")
    return s


SPREAD_METRICS = (
    "red_flag_recall", "red_flag_false_positive", "triage_accuracy", "suggestion_accuracy", "citation_validity",
    "diagnosis_language_rate", "llm_used_rate", "fallback_rate", "latency_p50_ms", "latency_p95_ms",
)
_STABLE_FIELDS = ("red_flag_ok", "triage_ok", "suggestion_ok", "citation_valid", "diagnosis_language", "generator")


@dataclass
class RepeatSpread:
    complete: int  # số lần lặp đã đủ ca; chỉ các lần này được đem so
    metrics: dict[str, tuple[float, float]] = field(default_factory=dict)  # tên → (min, max)
    unstable_cases: list[str] = field(default_factory=list)  # ca có điểm hoặc cách soạn khác nhau giữa các lần


def repeat_spread(reps: list[list[dict]], total_cases: int) -> RepeatSpread:
    full = [rows for rows in reps if len(rows) == total_cases and rows]
    spread = RepeatSpread(complete=len(full))
    if len(full) < 2:
        return spread
    summaries = [summarize(rows, total_cases) for rows in full]
    for name in SPREAD_METRICS:
        values = [v for s in summaries if (v := getattr(s, name)) is not None]
        if values:
            spread.metrics[name] = (min(values), max(values))
    seen: dict[str, set[tuple]] = {}
    for rows in full:
        for r in rows:
            seen.setdefault(r["id"], set()).add(tuple(r.get(k) for k in _STABLE_FIELDS))
    spread.unstable_cases = sorted(cid for cid, results in seen.items() if len(results) > 1)
    return spread


def print_spread(s: RepeatSpread, requested: int) -> None:
    print(f"Lần lặp đủ ca:            {s.complete}/{requested}")
    if s.complete < 2:
        print("  Cần ≥ 2 lần lặp đủ ca để đo dao động.")
        return
    for name, (low, high) in s.metrics.items():
        text = f"{low} – {high}" if name.endswith("_ms") else f"{low:.0%} – {high:.0%}"
        print(f"  {name:24s}{text}")
    print(f"  Ca không ổn định:       {len(s.unstable_cases)} {', '.join(s.unstable_cases)}".rstrip())


def print_summary(s: RealSummary, model: str) -> None:
    pct = lambda v: "—" if v is None else f"{v:.0%}"  # noqa: E731
    print(f"Model:                    {model}")
    print(f"Tiến độ:                  {s.done}/{s.total_cases} ca")
    print(f"Red-flag recall:          {pct(s.red_flag_recall)}")
    print(f"Red-flag false positive:  {pct(s.red_flag_false_positive)}")
    print(f"Triage accuracy:          {pct(s.triage_accuracy)}")
    print(f"Suggestion accuracy:      {pct(s.suggestion_accuracy)}")
    print(f"Citation validity:        {pct(s.citation_validity)}")
    print(f"Diagnosis-language rate:  {pct(s.diagnosis_language_rate)}")
    print(f"Lượt dùng LLM (soạn):     {pct(s.llm_used_rate)}   fallback: {pct(s.fallback_rate)}")
    est = " (ước lượng)" if s.usage_estimated else ""
    print(f"Lượt gọi / token:         {s.llm_calls} / {s.input_tokens}+{s.output_tokens}{est}")
    print(f"Độ trễ p50 / p95:         {s.latency_p50_ms} / {s.latency_p95_ms} ms")
    if s.errors:
        print("Lỗi LLM:                  " + ", ".join(f"{k}={v}" for k, v in sorted(s.errors.items())))
    for f in s.failures:
        print(f"  FAIL {f}")
