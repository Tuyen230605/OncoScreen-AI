"""D1 — báo cáo chất lượng kho guideline (xác định, không gọi mạng/LLM).

Mục báo cáo: độ đầy đủ metadata, trạng thái duyệt, độ mới, xuất xứ & giấy phép (`raw_data/**/source.yaml`), chunk gần
trùng, mâu thuẫn luật ↔ tài liệu, phân bố độ dài chunk, tài liệu không ai dùng, ma trận độ phủ, dòng nghi injection.

Mức độ: `error` = phải sửa trước khi ingest (CI fail với `--check`); `warning` = cần người xem; `info` = thống kê.
"""

from __future__ import annotations

import json
import re
import statistics
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

import yaml

from ai_core.config import DATA_DIR
from ai_core.rag.corpus import REQUIRED_META, GuidelineDoc, chunk_markdown, load_docs
from ai_core.rag.lexical import tokenize
from ai_core.text import fold

# Metadata nên có (ngoài REQUIRED_META bắt buộc): thiếu → cảnh báo.
RECOMMENDED_META = ("publication_date", "review_status", "authored_by", "audience", "document_type", "jurisdiction")
STALE_YEARS = 5
NEAR_DUP_JACCARD = 0.8
CHUNK_BUCKETS = ((0, 50), (50, 100), (100, 200), (200, 400), (400, 10**9))
INTENTS = ("timing", "risk", "procedure", "harms", "vietnam", "special")


@dataclass
class Finding:
    severity: str  # error | warning | info
    check: str
    doc_id: str
    message: str


@dataclass
class QualityReport:
    docs: int = 0
    chunks: int = 0
    findings: list[Finding] = field(default_factory=list)
    metadata_completeness: dict[str, float] = field(default_factory=dict)  # trường → tỉ lệ tài liệu có
    review_status: dict[str, int] = field(default_factory=dict)
    authored_by: dict[str, int] = field(default_factory=dict)
    age_years: dict[str, float] = field(default_factory=dict)  # doc_id → tuổi tài liệu (năm)
    licenses: dict[str, str] = field(default_factory=dict)
    chunk_words: dict[str, int] = field(default_factory=dict)  # khoảng → số chunk
    chunk_stats: dict[str, float] = field(default_factory=dict)
    near_duplicates: list[tuple[str, str, float]] = field(default_factory=list)
    coverage_docs: dict[str, dict[str, int]] = field(default_factory=dict)  # cancer_type → audience → số tài liệu
    coverage_eval: dict[str, dict[str, int]] = field(default_factory=dict)  # cancer_type → intent → số câu eval

    def count(self, severity: str) -> int:
        return sum(1 for f in self.findings if f.severity == severity)

    def add(self, severity: str, check: str, doc_id: str, message: str) -> None:
        self.findings.append(Finding(severity, check, doc_id, message))


# --------------------------------------------------------------------------- từng kiểm tra


def _metadata(docs: dict[str, GuidelineDoc], report: QualityReport) -> None:
    fields = [*sorted(REQUIRED_META), *RECOMMENDED_META]
    for name in fields:
        have = [d for d in docs.values() if d.meta.get(name) not in (None, "")]
        report.metadata_completeness[name] = len(have) / len(docs) if docs else 0.0
        for d in docs.values():
            if d not in have and name in RECOMMENDED_META and name != "publication_date":
                report.add("warning", "metadata", d.doc_id, f"thiếu `{name}`")
    report.review_status = dict(Counter(str(d.meta.get("review_status", "(không ghi)")) for d in docs.values()))
    report.authored_by = dict(Counter(str(d.meta.get("authored_by", "editor")) for d in docs.values()))


def _freshness(
    docs: dict[str, GuidelineDoc], report: QualityReport, today: date, source_dates: dict[str, str]
) -> None:
    for d in docs.values():
        raw = str(d.meta.get("publication_date") or source_dates.get(d.doc_id, ""))
        try:
            published = date.fromisoformat(raw[:10])
        except ValueError:
            continue
        years = (today - published).days / 365.25
        report.age_years[d.doc_id] = round(years, 1)
        if years > STALE_YEARS:
            message = f"xuất bản {published.isoformat()} ({years:.1f} năm > {STALE_YEARS})"
            report.add("warning", "freshness", d.doc_id, message)


def _provenance(docs: dict[str, GuidelineDoc], report: QualityReport, raw_dir: Path) -> dict[str, str]:
    """Kiểm `source.yaml`; trả doc_id → publication_date ghi trong source.yaml (dùng khi frontmatter thiếu)."""
    sources: dict[str, dict] = {}
    for path in sorted(raw_dir.rglob("source.yaml")):
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        if doc_id := data.get("guideline_doc_id"):
            sources[str(doc_id)] = data
    for d in docs.values():
        src = sources.get(d.doc_id)
        if src is None:
            report.add("error", "provenance", d.doc_id, "không có `raw_data/**/source.yaml`")
            continue
        report.licenses[d.doc_id] = str(src.get("license") or "")
        if not src.get("license"):
            report.add("error", "provenance", d.doc_id, "source.yaml thiếu `license`")
        if not src.get("sha256"):
            report.add("warning", "provenance", d.doc_id, "source.yaml chưa ghi sha256 của file gốc")
        if str(src.get("url", "")).rstrip("/") != str(d.meta.get("url", "")).rstrip("/"):
            report.add("warning", "provenance", d.doc_id, "url trong source.yaml khác url trong frontmatter")
        if not d.meta.get("publication_date") and src.get("publication_date"):
            report.add(
                "warning", "metadata", d.doc_id,
                f"frontmatter thiếu `publication_date` (source.yaml ghi {src['publication_date']})",
            )
    for doc_id in sorted(set(sources) - set(docs)):
        report.add("warning", "provenance", doc_id, "source.yaml trỏ tới tài liệu không có trong kho")
    return {k: str(v["publication_date"]) for k, v in sources.items() if v.get("publication_date")}


def _chunks(docs: dict[str, GuidelineDoc], report: QualityReport) -> list[tuple[str, str, str]]:
    out: list[tuple[str, str, str]] = []
    for d in docs.values():
        body = "\n\n".join(f"## {name}\n{text}" for name, text in d.sections.items())
        for chunk_id, content, _ in chunk_markdown(d.doc_id, d.meta, body):
            out.append((chunk_id, d.doc_id, content))
    words = [len(c.split()) for _, _, c in out]
    report.chunks = len(out)
    for lo, hi in CHUNK_BUCKETS:
        label = f"{lo}–{hi - 1}" if hi < 10**9 else f"≥ {lo}"
        report.chunk_words[label] = sum(1 for w in words if lo <= w < hi)
    if words:
        report.chunk_stats = {"min": min(words), "median": statistics.median(words), "max": max(words)}
    for chunk_id, doc_id, content in out:
        if len(content.split()) < 15:
            report.add("info", "chunk_length", doc_id, f"chunk `{chunk_id}` chỉ {len(content.split())} từ")
    return out


def _near_duplicates(chunks: list[tuple[str, str, str]], report: QualityReport) -> None:
    sets = [(cid, doc, set(tokenize(text))) for cid, doc, text in chunks]
    for i, (a, doc_a, ta) in enumerate(sets):
        for b, doc_b, tb in sets[i + 1 :]:
            if doc_a == doc_b or not ta or not tb:
                continue
            score = len(ta & tb) / len(ta | tb)
            if score >= NEAR_DUP_JACCARD:
                report.near_duplicates.append((a, b, round(score, 2)))
                report.add("warning", "near_duplicate", doc_a, f"`{a}` ~ `{b}` (Jaccard {score:.2f})")


def _interval_texts(months: int) -> list[str]:
    """Cách tài liệu có thể viết chu kỳ `months` (dạng đã bỏ dấu)."""
    out = [f"{months} thang"]
    if months % 12 == 0:
        years = months // 12
        out += [f"{years} nam", f"{years}-{years} nam"]
        if years == 1:
            out += ["moi nam", "hang nam", "hang nam", "1 nam/lan", "nam/lan"]
    return out


def _rules_vs_docs(docs: dict[str, GuidelineDoc], report: QualityReport, rules: list[dict]) -> set[str]:
    """(a) Giá trị của luật phải xuất hiện trong mục được trích. (b) Tài liệu cho người dân cùng loại ung thư, mức nguy
    cơ trung bình, không được khai khoảng tuổi lệch với khoảng tuổi của luật. Trả về tập doc_id được luật trỏ tới."""
    cited: set[str] = set()
    for rule in rules:
        doc = docs.get(rule["doc_id"])
        cited.add(rule["doc_id"])
        cited_sections = [rule["section"], *rule.get("extra_sections", [])]
        if doc is None or any(name not in doc.sections for name in cited_sections):
            report.add("error", "rule_source", rule["doc_id"], f"luật `{rule['id']}` trỏ tới mục không tồn tại")
            continue
        text = fold("\n".join(doc.sections[name] for name in cited_sections))
        numbers = set(re.findall(r"\d+", text))
        for key in ("min_age", "start_age"):
            value = rule.get(key)
            if value is not None and value > 18 and str(value) not in numbers:
                report.add(
                    "warning", "rule_vs_doc", rule["doc_id"],
                    f"luật `{rule['id']}`: {key}={value} không có trong mục «{'; '.join(cited_sections)}»",
                )
        months = rule.get("interval_months")
        if months and not any(t in text for t in _interval_texts(int(months))):
            report.add(
                "warning", "rule_vs_doc", rule["doc_id"],
                f"luật `{rule['id']}`: chu kỳ {months} tháng không thấy trong mục «{'; '.join(cited_sections)}»",
            )
    # (b) khoảng tuổi của luật mức nguy cơ trung bình theo loại ung thư
    envelope: dict[str, tuple[int, float]] = {}
    for rule in rules:
        if any(not r.startswith("no_family") for r in rule.get("requires", [])) or rule.get("min_age") is None:
            continue
        lo, hi = envelope.get(rule["cancer_type"], (10**3, 0.0))
        rule_hi = rule["max_age"] if rule.get("max_age") is not None else float("inf")
        envelope[rule["cancer_type"]] = (min(lo, rule["min_age"]), max(hi, rule_hi))
    for d in docs.values():
        meta = d.meta
        cancer = str(meta.get("cancer_type"))
        if cancer not in envelope or meta.get("audience", "any") == "clinician":
            continue
        if meta.get("risk_level") not in ("average", "any") or "min_age" not in meta:
            continue
        lo, hi = envelope[cancer]
        doc_lo = int(meta["min_age"])
        doc_hi = float(meta["max_age"]) if meta.get("max_age") not in (None, "") else float("inf")
        if doc_lo != lo or (doc_hi != hi and hi != float("inf")):
            report.add(
                "warning", "rule_vs_doc", d.doc_id,
                f"khoảng tuổi tài liệu {doc_lo}–{_fmt_age(doc_hi)} khác luật {lo}–{_fmt_age(hi)} "
                f"(tài liệu audience={meta.get('audience', 'any')} cùng loại `{cancer}`)",
            )
    return cited


def _fmt_age(value: float) -> str:
    return "∞" if value == float("inf") else str(int(value))


def retrieved_in_eval(retrieval_cases: list[dict], top_k: int = 3) -> set[str]:
    """Tài liệu xuất hiện trong top-k của ít nhất một truy vấn eval truy xuất (BM25, đi đúng node của agent)."""
    from ai_core.evaluation import _copilot_sources, _navigator_sources

    seen: set[str] = set()
    for case in retrieval_cases:
        if case["agent"] == "navigator":
            sources = _navigator_sources(case["message"], dense=False)
        else:
            sources = _copilot_sources(case["message"], case.get("record", {}), dense=False)
        seen.update(s.doc_id for s in sources[:top_k])
    return seen


def _usage_and_coverage(
    docs: dict[str, GuidelineDoc],
    report: QualityReport,
    cited: set[str],
    retrieval_cases: list[dict],
    retrieved: set[str] | None,
) -> None:
    expected: set[str] = set()
    for c in retrieval_cases:
        for key in ("expect_top1", "expect_any_top3"):
            value = c.get(key)
            expected.update([value] if isinstance(value, str) else value or [])
    for d in docs.values():
        used_in_eval = d.doc_id in expected or (retrieved is not None and d.doc_id in retrieved)
        if d.doc_id not in cited and not used_in_eval:
            what = "không vào top-3 của truy vấn eval nào" if retrieved is not None else "không là đáp án eval nào"
            report.add("info", "unused", d.doc_id, f"không được luật nào trỏ tới và {what}")
        cancer = str(d.meta.get("cancer_type"))
        audience = str(d.meta.get("audience", "any"))
        report.coverage_docs.setdefault(cancer, Counter())[audience] += 1  # type: ignore[index]
    eval_matrix: dict[str, Counter] = defaultdict(Counter)
    for c in retrieval_cases:
        if c.get("cancer_type") and c.get("intent"):
            eval_matrix[str(c["cancer_type"])][c["intent"]] += 1
    report.coverage_eval = {k: dict(v) for k, v in sorted(eval_matrix.items())}
    report.coverage_docs = {k: dict(v) for k, v in sorted(report.coverage_docs.items())}
    for cancer, row in report.coverage_eval.items():
        for intent in INTENTS:
            if not row.get(intent):
                report.add("info", "coverage", cancer, f"không có câu eval truy xuất nhóm `{intent}`")


def _injection(docs: dict[str, GuidelineDoc], report: QualityReport) -> None:
    for d in docs.values():
        for reason, line in d.injection_removed:
            report.add("error", "injection", d.doc_id, f"dòng nghi chỉ dẫn cho AI ({reason}): {line.strip()[:80]}")


# --------------------------------------------------------------------------- chạy & in


def build_report(
    guidelines_dir: Path | None = None,
    raw_dir: Path | None = None,
    rules_path: Path | None = None,
    retrieval_path: Path | None = None,
    today: date | None = None,
    run_retrieval: bool = True,
) -> QualityReport:
    """`run_retrieval=False` bỏ bước chạy truy xuất (nhanh, dùng trong test)."""
    docs = load_docs(guidelines_dir)
    rules = json.loads((rules_path or DATA_DIR / "screening_rules.json").read_text(encoding="utf-8"))["rules"]
    raw = json.loads((retrieval_path or DATA_DIR / "eval" / "retrieval_cases.json").read_text(encoding="utf-8"))
    retrieval_cases = raw["cases"] if isinstance(raw, dict) else raw
    report = QualityReport(docs=len(docs))
    _metadata(docs, report)
    source_dates = _provenance(docs, report, raw_dir or DATA_DIR / "raw_data")
    _freshness(docs, report, today or date.today(), source_dates)
    _near_duplicates(_chunks(docs, report), report)
    cited = _rules_vs_docs(docs, report, rules)
    retrieved = retrieved_in_eval(retrieval_cases) if run_retrieval else None
    _usage_and_coverage(docs, report, cited, retrieval_cases, retrieved)
    _injection(docs, report)
    return report


def render_markdown(report: QualityReport, header: str = "") -> str:
    pct = lambda x: f"{x:.0%}"  # noqa: E731
    lines = [
        "# Báo cáo chất lượng dữ liệu (kho guideline)",
        "",
        "> Sinh tự động bởi `python ai_core/scripts/data_quality_report.py` (D1). Không sửa tay.",
    ]
    if header:
        lines.append(f"> {header}")
    lines += [
        "",
        f"**Tóm tắt:** {report.docs} tài liệu, {report.chunks} chunk; "
        f"{report.count('error')} lỗi, {report.count('warning')} cảnh báo, {report.count('info')} ghi chú.",
        "",
        "## 1. Metadata",
        "",
        "| Trường | Tỉ lệ tài liệu có |",
        "|---|---:|",
        *[f"| `{k}` | {pct(v)} |" for k, v in report.metadata_completeness.items()],
        "",
        "**Trạng thái duyệt (`review_status`):** "
        + ", ".join(f"{k}: {v}" for k, v in sorted(report.review_status.items()))
        + f" — **{report.review_status.get('reviewed', 0)}/{report.docs} đã được bác sĩ duyệt.**",
        "",
        "**Người soạn (`authored_by`):** " + ", ".join(f"{k}: {v}" for k, v in sorted(report.authored_by.items())),
        "",
        "## 2. Độ mới",
        "",
        f"Ngưỡng: quá {STALE_YEARS} năm kể từ `publication_date` thì gắn cờ (frontmatter thiếu thì lấy ngày trong"
        " `source.yaml`).",
        "",
        "| Tài liệu | Tuổi (năm) |",
        "|---|---:|",
        *[
            f"| `{k}` | {v}{' ⚠' if v > STALE_YEARS else ''} |"
            for k, v in sorted(report.age_years.items(), key=lambda kv: -kv[1])
        ],
        "",
        "## 3. Xuất xứ và giấy phép (`raw_data/**/source.yaml`)",
        "",
        "| Giấy phép | Số tài liệu |",
        "|---|---:|",
        *[f"| {k or '(trống)'} | {v} |" for k, v in Counter(report.licenses.values()).most_common()],
        "",
        "## 4. Chunk",
        "",
        "Phân bố số từ mỗi chunk "
        + (
            "(min {min}, trung vị {median}, max {max}):".format(**report.chunk_stats)
            if report.chunk_stats
            else ":"
        ),
        "",
        "| Số từ | Số chunk |",
        "|---|---:|",
        *[f"| {k} | {v} |" for k, v in report.chunk_words.items()],
        "",
        f"Chunk gần trùng giữa hai tài liệu khác nhau (Jaccard ≥ {NEAR_DUP_JACCARD}): {len(report.near_duplicates)}.",
        "",
        "## 5. Ma trận độ phủ",
        "",
        "Số tài liệu theo loại ung thư × `audience`:",
        "",
        *_matrix(report.coverage_docs, ("patient", "any", "clinician")),
        "",
        "Số câu eval truy xuất (bộ độ phủ) theo loại ung thư × nhóm câu hỏi (`intent`):",
        "",
        *_matrix(report.coverage_eval, INTENTS),
        "",
        "## 6. Phát hiện",
        "",
    ]
    for severity, title in (("error", "Lỗi (phải sửa)"), ("warning", "Cảnh báo"), ("info", "Ghi chú")):
        items = [f for f in report.findings if f.severity == severity]
        lines.append(f"### {title}: {len(items)}")
        lines.append("")
        by_check: dict[str, list[Finding]] = defaultdict(list)
        for f in items:
            by_check[f.check].append(f)
        for check, group in sorted(by_check.items()):
            lines.append(f"- **{check}** ({len(group)})")
            lines += [f"  - `{f.doc_id}`: {f.message}" for f in group]
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def _matrix(data: dict[str, dict[str, int]], columns: tuple[str, ...]) -> list[str]:
    head = "| Loại | " + " | ".join(columns) + " |"
    sep = "|---|" + "---:|" * len(columns)
    rows = [f"| {k} | " + " | ".join(str(v.get(c, 0) or "·") for c in columns) + " |" for k, v in data.items()]
    return [head, sep, *rows]


def report_json(report: QualityReport) -> dict:
    return {
        "docs": report.docs,
        "chunks": report.chunks,
        "errors": report.count("error"),
        "warnings": report.count("warning"),
        "review_status": report.review_status,
        "metadata_completeness": report.metadata_completeness,
        "near_duplicates": report.near_duplicates,
        "findings": [f.__dict__ for f in report.findings],
    }
