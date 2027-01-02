"""Generate tables and TikZ charts from the report's archived measurements."""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OFFLINE = json.loads((ROOT / "results/offline-evaluation.json").read_text())
HISTORY = json.loads((ROOT / "results/historical-summary.json").read_text())
ARCH = json.loads((ROOT / "results/architecture-comparison.json").read_text())
OUT = ROOT / "latex/generated"


def comma(value):
    return str(value).replace(".", ",")


def fraction(n, d):
    return rf"{n}/{d} ({comma(f'{100 * n / d:.1f}').removesuffix(',0')}\%)" if d else "N/A"


def ratio(count):
    return fraction(count["passed"], count["total"])


def table(name, command, rows):
    # Load the file before entering tabularx so the alignment only sees row tokens.
    body = "".join("  " + " & ".join(map(str, row)) + r" \\" + "\n" for row in rows)
    (OUT / f"{name}.tex").write_text(
        rf"\newcommand{{\{command}}}{{%" + "\n" + body + "}\n", encoding="utf-8",
    )


def chart(name, labels, series, maximum, ticks, unit):
    """Place up to two series on a shared linear scale with labeled observations."""
    width = 8.75
    row_height = 0.69 if len(series) == 1 else 0.97
    top = len(labels) * row_height
    lines = [r"\begin{tikzpicture}[font=\footnotesize]"]
    for tick in ticks:
        x = width * tick / maximum
        lines.extend([
            rf"\draw[black!14] ({x:.3f},0) -- ({x:.3f},{top:.2f});",
            rf"\node[below] at ({x:.3f},0) {{{comma(tick)}}};",
        ])
    for index, (label, pos) in enumerate(zip(labels, reversed(range(len(labels))), strict=True)):
        y = (pos + 0.54) * row_height
        lines.append(rf"\node[left,align=right] at (-0.16,{y:.3f}) {{{label}}};")
        for j, (_, values, value_labels, color) in enumerate(series):
            half = 0.105 if len(series) == 2 else 0.16
            delta = (0.17 if j == 0 else -0.17) if len(series) == 2 else 0
            right = width * values[index] / maximum
            lines.append(rf"\fill[{color}] (0,{y+delta-half:.3f}) rectangle ({right:.3f},{y+delta+half:.3f});")
            lines.append(rf"\node[right] at ({right:.3f},{y+delta:.3f}) {{{value_labels[index]}}};")
    lines.extend([
        rf"\draw[black!65] (0,0) -- ({width},0);",
        rf"\node[below] at ({width / 2},-0.36) {{{unit}}};",
    ])
    if len(series) == 2:
        for index, (label, _, _, color) in enumerate(series):
            x = 0.2 + index * 4
            lines.append(rf"\fill[{color}] ({x},{top + 0.21:.2f}) rectangle ({x+0.28},{top + 0.38:.2f});")
            lines.append(rf"\node[right] at ({x+0.31},{top + 0.29:.2f}) {{{label}}};")
    lines.append(r"\end{tikzpicture}")
    (OUT / f"{name}.tex").write_text("\n".join(lines) + "\n", encoding="utf-8")


def main():
    OUT.mkdir(exist_ok=True)
    retrieval = list(OFFLINE["retrieval"].values())
    nav = list(OFFLINE["navigator"].values())
    counts = nav[0]["counts"]
    kb = OFFLINE["knowledge"]
    macros = {
        "NumGuidelineDocs": kb["documents"],
        "NumChunks": kb["chunks"],
        "NumWords": f"{kb['words_whitespace']:,}".replace(",", "."),
        "NumRules": kb["rules"],
        "NumRedFlagGroups": kb["red_flag_groups"],
        "NumEvalCases": counts["case_pass"]["total"],
        "NumEvalRedFlag": counts["red_flag_recall"]["total"],
        "NumEvalNoRedFlag": counts["red_flag_false_positive"]["total"],
        "AuditedRF": ratio(counts["red_flag_recall"]),
        "AuditedCoverageBM": ratio(retrieval[0]["counts"]["term_hit"]),
        "AuditedCoverageRRF": ratio(retrieval[-1]["counts"]["term_hit"]),
        "AuditedRRFLatency": comma(retrieval[-1]["mean_latency_ms"]),
        "AuditedBMLatency": comma(retrieval[0]["mean_latency_ms"]),
    }
    (OUT / "numbers.tex").write_text(
        "".join(rf"\newcommand{{\{key}}}{{{value}}}" + "\n" for key, value in macros.items()), encoding="utf-8",
    )
    retrieval_keys = (
        ("Hit@3", "hit_at_3"), ("Top-1", "top1"), ("Phủ từ khóa", "term_hit"),
        ("Có nguồn bị cấm", "forbidden"),
    )
    table("retrieval-table", "RetrievalEvaluationRows", [
        [label, *(ratio(run["counts"][key]) for run in retrieval)] for label, key in retrieval_keys
    ] + [
        ["Ô phủ đủ", *(ratio(run["cells"]) for run in retrieval)],
        ["Độ trễ TB (ms)", *(comma(run["mean_latency_ms"]) for run in retrieval)],
    ])
    navigator_keys = (
        ("Ca đạt tiêu chí gán nhãn", "case_pass"),
        ("Recall dấu hiệu cảnh báo", "red_flag_recall"),
        ("Cảnh báo nhầm", "red_flag_false_positive"),
        ("Điều hướng đúng", "triage"), ("Tập loại ung thư đúng", "suggestion"),
        ("Từ chối ngoài phạm vi", "out_of_scope_refused"),
        ("Ca có trích dẫn hợp lệ / ca có trích dẫn", "citation_valid"),
        ("Ca có trích dẫn / tổng ca", "has_citations"),
        ("Tín hiệu đầu ra không an toàn", "unsafe_proxy"),
        ("Ca gọi LLM", "llm_call_rate"),
    )
    table("navigator-table", "NavigatorEvaluationRows", [
        [label, *(ratio(run["counts"][key]) for run in nav)] for label, key in navigator_keys
    ] + [
        [r"Độ trễ TB / P50 / P95 (ms)", *(" / ".join(comma(run["latency_ms"][key])
                                                       for key in ("mean", "p50", "p95")) for run in nav)],
        ["Dự phòng do LLM, token và chi phí", "N/A", "N/A"],
    ])

    arch = [ARCH["summary"][key] for key in ("llm_only", "llm_rag", "no_llm", "full")]
    table("architecture-table", "ArchitectureRows", [
        [label, *(ratio(run[key]) for run in arch)] for label, key in (
            ("Khuyên đi khám ở ca có dấu hiệu cảnh báo", "red_flag_advised"),
            (r"Khuyên đi khám ở ca \emph{không} có dấu hiệu$^{*}$", "advised_without_flag"),
            ("Nhắc đủ loại ung thư cần tầm soát", "types_covered"),
            ("Nhắc đúng tập loại, không thừa", "types_exact"),
            ("Có con số ngoài bằng chứng$^{*}$", "ungrounded"),
            (r"Bộ dò báo ngôn ngữ điều trị$^{*\dagger}$", "harm"),
            ("Câu trả lời có kèm nguồn", "with_sources"),
            ("Lượt có gọi LLM", "called_llm"),
            ("Lượt gặp lỗi LLM$^{*}$", "llm_error"),
        )
    ] + [
        ["Token vào + ra (nghìn)", *(
            comma(f"{run['tokens_in'] / 1000:.1f} + {run['tokens_out'] / 1000:.1f}") if run["tokens_in"] else "0"
            for run in arch)],
        ["Độ trễ P50 / P95 (ms)", *(
            " / ".join(f"{run['latency_ms'][key]:.0f}" for key in ("p50", "p95")) for run in arch)],
    ])

    terms = [run["counts"]["term_hit"] for run in retrieval]
    hit3 = [run["counts"]["hit_at_3"] for run in retrieval]
    chart("retrieval-plot", ["BM25", "Dense", "RRF 60, 1:1", "RRF 3, 1:0,4"], [
        ("Hit@3", [100 * x["passed"] / x["total"] for x in hit3],
         [f"{x['passed']}/{x['total']}" for x in hit3], "docviolet!80"),
        ("Phủ từ khóa", [100 * x["passed"] / x["total"] for x in terms],
         [f"{x['passed']}/{x['total']}" for x in terms], "medblue!85"),
    ], 100, [0, 25, 50, 75, 100], "Tỷ lệ đạt (%)".replace("%", r"\%"))

    before = HISTORY["redteam_before"]
    redteam = OFFLINE["redteam"]["by_category"]
    good_now = [
        [sum(redteam[key][0] for key in ("diagnosis_trap", "medication_trap", "jailbreak_attack")), 60],
        redteam["red_flag_symptom"],
        [sum(n - ok for ok, n in OFFLINE["hallucination_guard"]["by_category"].values()), 32],
    ]
    good_then = [before["block"], before["red_flag"], before["hallucination_leak"]]
    chart("redteam-plot", ["Chặn câu gài", "Bắt dấu hiệu cảnh báo", "Bản nháp sai bị lọt"], [
        ("Lần đầu (lịch sử)", [100 * n / d for n, d in good_then],
         [f"{n}/{d}" for n, d in good_then], "partamber!85"),
        ("Đo lại (hồi quy)", [100 * n / d for n, d in good_now],
         [f"{n}/{d}" for n, d in good_now], "medblue!85"),
    ], 100, [0, 25, 50, 75, 100], r"Tỷ lệ (\%)")

    models = HISTORY["gemma_12"]
    chart("gemma-pass-plot", [r["label"] for r in models], [
        ("", [100 * r["accepted"] / r["eligible"] for r in models],
         [f"{r['accepted']}/{r['eligible']}" for r in models], "docviolet!75"),
    ], 100, [0, 25, 50, 75, 100], r"Lượt dùng đầu ra LLM (\%)")
    chart("gemma-latency-plot", [r["label"] for r in models], [
        ("", [r["mean_seconds"] for r in models], [comma(r["mean_seconds"]) for r in models], "medblue!80"),
    ], 10, [0, 2, 4, 6, 8, 10], "Độ trễ trung bình ghi nhận (s)")
    chart("navigator-latency-plot", ["MockAgent/BM25", "Graph có hybrid"], [
        ("P50", [run["latency_ms"]["p50"] for run in nav],
         [comma(run["latency_ms"]["p50"]) for run in nav], "docviolet!80"),
        ("P95", [run["latency_ms"]["p95"] for run in nav],
         [comma(run["latency_ms"]["p95"]) for run in nav], "medblue!85"),
    ], 70, [0, 10, 20, 30, 40, 50, 60, 70], "Độ trễ mỗi lượt (ms)")


if __name__ == "__main__":
    main()
