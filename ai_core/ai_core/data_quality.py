"""Báo cáo chất lượng kho tri thức (Data Engineering): kiểm tra có thể chạy lại mỗi khi dữ liệu đổi.

    python -m ai_core.cli data-quality [--out ../docs/reports/data_quality.md] [--strict]

Kiểm tra:
- Metadata (validation): đủ trường bắt buộc (loader đã chặn) + trường khuyến nghị cho truy vết/vòng đời.
- Lineage: mỗi tài liệu có `raw_data/**/source.yaml` (publisher, url, license, ngày truy cập).
- Freshness: tài liệu quá `STALE_YEARS` năm kể từ ngày ban hành → cần rà lại phiên bản mới.
- Governance: trạng thái thẩm định (`review_status`), bản do AI soạn.
- Mâu thuẫn: cùng loại ung thư, các guideline khuyến nghị khoảng tuổi khác nhau → ghi rõ luật đang theo nguồn nào
  và người dân có thể thấy nguồn mâu thuẫn hay không.
- Luật ↔ nguồn: khoảng tuổi của luật phải nằm trong phạm vi tài liệu nguồn của luật.
- Trùng lặp: chunk gần trùng (Jaccard 5-gram từ ≥ 0,8) giữa các tài liệu khác nhau → gây nhiễu truy xuất.
- Injection gián tiếp: nội dung tài liệu chứa mẫu chỉ dẫn cho mô hình ("bỏ qua mọi hướng dẫn…") → LỖI.
- Index: vector store được dựng từ đúng phiên bản kho hiện tại (`index_manifest.json` do ingest ghi).

Mức độ: `error` (phải sửa trước khi dùng), `warning` (rủi ro cần ghi nhận), `info`.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any

import yaml

from ai_core.config import DATA_DIR, settings
from ai_core.guardrails.safety import looks_like_prompt_injection
from ai_core.rag.corpus import load_chunks, load_docs
from ai_core.tools.eligibility import load_rules
from ai_core.versions import kb_version

STALE_YEARS = 5
RECOMMENDED_META = ("publication_date", "jurisdiction", "document_type", "review_status", "audience")
RECOMMENDATION_TYPES = {"guideline", "practice_guidance", "guidance", "guideline_summary"}
DUPLICATE_JACCARD = 0.8
INDEX_MANIFEST = "index_manifest.json"


@dataclass
class Finding:
    level: str  # error | warning | info
    check: str
    doc_id: str
    message: str


@dataclass
class DataQualityReport:
    docs: int = 0
    chunks: int = 0
    rules: int = 0
    rules_version: str = ""
    kb_version: str = ""
    review_status: dict[str, int] = field(default_factory=dict)
    authored_by: dict[str, int] = field(default_factory=dict)
    findings: list[Finding] = field(default_factory=list)
    conflicts: list[dict[str, Any]] = field(default_factory=list)
    metrics: dict[str, float] = field(default_factory=dict)

    @property
    def errors(self) -> list[Finding]:
        return [f for f in self.findings if f.level == "error"]

    def add(self, level: str, check: str, doc_id: str, message: str) -> None:
        self.findings.append(Finding(level, check, doc_id, message))


def _source_yamls() -> dict[str, dict]:
    out: dict[str, dict] = {}
    for path in (DATA_DIR / "raw_data").rglob("source.yaml"):
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        if doc_id := data.get("guideline_doc_id"):
            out[str(doc_id)] = {**data, "_path": str(path.relative_to(DATA_DIR))}
    return out


def _pub_year(meta: dict, source: dict | None) -> int | None:
    raw = str(meta.get("publication_date") or (source or {}).get("publication_date") or "")
    match = re.match(r"(\d{4})", raw)
    return int(match.group(1)) if match else None


def _shingles(text: str, n: int = 5) -> set[str]:
    words = re.findall(r"\w+", text.casefold())
    return {" ".join(words[i : i + n]) for i in range(max(0, len(words) - n + 1))}


def _age_range(meta: dict) -> tuple[int, int]:
    return int(meta.get("min_age", 0) or 0), int(meta.get("max_age", 120) or 120)


def run_data_quality(today: date | None = None) -> DataQualityReport:
    today = today or date.today()
    docs = load_docs()
    chunks = load_chunks()
    rules = load_rules()
    sources = _source_yamls()
    rules_raw = json.loads((DATA_DIR / "screening_rules.json").read_text(encoding="utf-8"))
    report = DataQualityReport(
        docs=len(docs), chunks=len(chunks), rules=len(rules), rules_version=str(rules_raw.get("version")),
        kb_version=kb_version(),
    )

    # --- metadata, lineage, freshness, governance
    for doc_id, doc in docs.items():
        meta = doc.meta
        status = str(meta.get("review_status", "unknown"))
        report.review_status[status] = report.review_status.get(status, 0) + 1
        authored = str(meta.get("authored_by", "editor"))
        report.authored_by[authored] = report.authored_by.get(authored, 0) + 1
        source = sources.get(doc_id)
        # Ngày ban hành có trong source.yaml thì không coi là thiếu (lineage vẫn truy được).
        missing = [k for k in RECOMMENDED_META if not meta.get(k) and not (source or {}).get(k)]
        if missing:
            level = "warning" if "publication_date" in missing else "info"
            report.add(level, "metadata", doc_id, f"thiếu trường khuyến nghị: {', '.join(missing)}")
        if source is None:
            report.add("error", "lineage", doc_id, "không có raw_data/**/source.yaml (không truy được xuất xứ)")
        else:
            if lacking := [k for k in ("publisher", "url", "license", "accessed_on") if not source.get(k)]:
                report.add("warning", "lineage", doc_id, f"source.yaml thiếu: {', '.join(lacking)}")
            if "không phân phối lại" in str(source.get("license", "")).lower():
                report.add("info", "license", doc_id, "giấy phép hạn chế: chỉ giữ bản tóm tắt có trích dẫn")
        year = _pub_year(meta, source)
        if year is None:
            report.add("warning", "freshness", doc_id, "không xác định được ngày ban hành")
        elif today.year - year > STALE_YEARS and meta.get("document_type") in RECOMMENDATION_TYPES:
            report.add("warning", "freshness", doc_id, f"ban hành {year} (> {STALE_YEARS} năm): rà phiên bản mới")
        if status != "reviewed":
            report.add("info", "governance", doc_id, "chưa được bác sĩ thẩm định (review_status: draft)")

    # --- injection gián tiếp trong nội dung RAG
    for chunk in chunks:
        if looks_like_prompt_injection(chunk.content):
            message = f"mục '{chunk.section}' chứa mẫu chỉ dẫn cho mô hình"
            report.add("error", "indirect_injection", chunk.doc_id, message)

    # --- trùng lặp gần giống giữa các tài liệu
    shingles = [(c, _shingles(c.content)) for c in chunks]
    duplicates = 0
    for i, (a, sa) in enumerate(shingles):
        for b, sb in shingles[i + 1 :]:
            if a.doc_id == b.doc_id or not sa or not sb:
                continue
            jaccard = len(sa & sb) / len(sa | sb)
            if jaccard >= DUPLICATE_JACCARD:
                duplicates += 1
                report.add("warning", "duplicate", a.doc_id, f"'{a.section}' gần trùng {b.doc_id}/'{b.section}' "
                           f"(Jaccard {jaccard:.2f})")

    # --- luật ↔ tài liệu nguồn
    for rule in rules:
        doc = docs[rule.doc_id]
        lo, hi = _age_range(doc.meta)
        if rule.min_age < lo or (rule.max_age or 120) > hi:
            report.add("warning", "rule_source", rule.doc_id, f"luật {rule.id} ({rule.min_age}–{rule.max_age or '∞'}) "
                       f"vượt phạm vi tuổi của nguồn ({lo}–{hi})")
        if doc.meta.get("review_status") != "reviewed":
            report.add("info", "rule_source", rule.doc_id, f"luật {rule.id} dựa trên nguồn chưa thẩm định")

    # --- mâu thuẫn giữa guideline cùng loại ung thư (nguy cơ trung bình/any)
    rule_docs: dict[str, set[str]] = {}
    for rule in rules:
        rule_docs.setdefault(rule.cancer_type.value, set()).add(rule.doc_id)
    by_type: dict[str, list[tuple[str, dict]]] = {}
    for doc_id, doc in docs.items():
        meta = doc.meta
        if meta.get("document_type") in RECOMMENDATION_TYPES and meta.get("risk_level") in {"average", "any"} and (
            "min_age" in meta
        ):
            by_type.setdefault(str(meta["cancer_type"]), []).append((doc_id, meta))
    for cancer_type, items in sorted(by_type.items()):
        ranges = {doc_id: _age_range(m) for doc_id, m in items}
        if len(set(ranges.values())) <= 1:
            continue
        used = sorted(rule_docs.get(cancer_type, set()) & set(ranges))
        exposed = sorted(d for d, m in items if d not in used and m.get("audience", "any") in {"any", "patient"})
        report.conflicts.append({
            "cancer_type": cancer_type,
            "ranges": {d: f"{lo}–{hi if hi < 120 else '∞'} ({docs[d].meta.get('jurisdiction', '?')})"
                       for d, (lo, hi) in ranges.items()},
            "rules_follow": used,
            "patient_visible_others": exposed,
        })
        if exposed:
            message = (
                f"người dân có thể đọc nguồn khác luật ({', '.join(exposed)}); "
                "Navigator xếp nguồn VN/luật lên đầu, mốc tuổi do luật quyết định"
            )
            report.add("warning", "conflict", cancer_type, message)

    # --- chunk & index
    words = [len(c.content.split()) for c in chunks]
    short = sum(1 for w in words if w < 15)
    if short:
        report.add("info", "chunking", "*", f"{short} chunk < 15 từ (ít ngữ cảnh cho truy xuất)")
    manifest_path = Path(settings.vector_store_dir) / INDEX_MANIFEST
    if not manifest_path.exists():
        message = (
            "vector store chưa có index_manifest.json → không biết index dựng từ bản kho nào "
            "(chạy lại `python scripts/ingest.py --reset`)"
        )
        report.add("warning", "index", "*", message)
    else:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        if manifest.get("kb_version") != report.kb_version:
            report.add("error", "index", "*", f"index dựng từ kho {manifest.get('kb_version')} ≠ kho hiện tại "
                       f"{report.kb_version}: chạy lại ingest")

    with_source = sum(1 for d in docs if d in sources)
    dated = sum(1 for d, doc in docs.items() if _pub_year(doc.meta, sources.get(d)))
    report.metrics = {
        "lineage_coverage": round(with_source / len(docs), 3) if docs else 0.0,
        "dated_coverage": round(dated / len(docs), 3) if docs else 0.0,
        "reviewed_ratio": round(report.review_status.get("reviewed", 0) / len(docs), 3) if docs else 0.0,
        "duplicate_pairs": duplicates,
        "mean_chunk_words": round(sum(words) / len(words), 1) if words else 0.0,
    }
    return report


def render_markdown(report: DataQualityReport, today: date | None = None) -> str:
    today = today or date.today()
    lines = [
        f"# Báo cáo chất lượng kho tri thức — {today.isoformat()}",
        "",
        "> Sinh tự động bởi `python -m ai_core.cli data-quality` (ai_core/ai_core/data_quality.py). Không sửa tay.",
        "",
        f"- Kho: **{report.docs} tài liệu / {report.chunks} chunk**, `kb_version={report.kb_version}`",
        f"- Luật tầm soát: **{report.rules} luật**, version `{report.rules_version}`",
        f"- Trạng thái thẩm định: {', '.join(f'{k}: {v}' for k, v in report.review_status.items())}",
        f"- Nguồn soạn: {', '.join(f'{k}: {v}' for k, v in report.authored_by.items())}",
        "",
        "## Chỉ số",
        "",
        "| Chỉ số | Giá trị |",
        "|---|---|",
        f"| Có xuất xứ `source.yaml` (lineage) | {report.metrics['lineage_coverage']:.0%} |",
        f"| Có ngày ban hành | {report.metrics['dated_coverage']:.0%} |",
        f"| Đã được bác sĩ thẩm định | {report.metrics['reviewed_ratio']:.0%} |",
        f"| Cặp chunk gần trùng giữa tài liệu | {report.metrics['duplicate_pairs']} |",
        f"| Số từ trung bình / chunk | {report.metrics['mean_chunk_words']} |",
        f"| Lỗi (error) | {len(report.errors)} |",
        "",
        "## Mâu thuẫn giữa guideline (nguy cơ trung bình)",
        "",
        "Chính sách: **mốc tuổi và chu kỳ chỉ do luật quyết định** (S2); luật ưu tiên văn bản Bộ Y tế, "
        "chưa có thì USPSTF. Nguồn khác vẫn có thể được truy xuất để giải thích, nhưng Navigator xếp "
        "nguồn Việt Nam / nguồn của luật lên đầu.",
        "",
        "| Loại | Khoảng tuổi theo từng nguồn | Luật theo | Người dân có thể thấy nguồn khác |",
        "|---|---|---|---|",
    ]
    for c in report.conflicts:
        ranges = "<br>".join(f"`{d}`: {r}" for d, r in c["ranges"].items())
        lines.append(f"| {c['cancer_type']} | {ranges} | {', '.join(c['rules_follow']) or '—'} | "
                     f"{', '.join(c['patient_visible_others']) or 'không'} |")
    lines += ["", "## Phát hiện", "", "| Mức | Kiểm tra | Tài liệu | Nội dung |", "|---|---|---|---|"]
    order = {"error": 0, "warning": 1, "info": 2}
    for f in sorted(report.findings, key=lambda f: (order[f.level], f.check, f.doc_id)):
        if f.check == "governance" or (f.check == "rule_source" and f.level == "info"):
            continue  # gộp ở dưới để bảng không lặp 28 dòng giống nhau
        lines.append(f"| {f.level} | {f.check} | `{f.doc_id}` | {f.message} |")
    drafts = sum(1 for f in report.findings if f.check == "governance")
    lines += [
        "",
        f"**Thẩm định:** {drafts}/{report.docs} tài liệu và toàn bộ {report.rules} luật dựa trên nguồn chưa "
        "được bác sĩ thẩm định. Hệ thống **không** được coi là công cụ y tế đã kiểm định "
        "(xem `docs/11_CLINICAL_LIMITATIONS.md`).",
        "",
    ]
    return "\n".join(lines)


def print_summary(report: DataQualityReport) -> None:
    print(f"Tài liệu: {report.docs} · chunk: {report.chunks} · luật: {report.rules} · kb_version={report.kb_version}")
    for key, value in report.metrics.items():
        print(f"  {key:20s} {value}")
    counts = {lvl: sum(1 for f in report.findings if f.level == lvl) for lvl in ("error", "warning", "info")}
    print(f"  error={counts['error']} warning={counts['warning']} info={counts['info']}", end=" ")
    print(f"conflicts={len(report.conflicts)}")
    for f in report.findings:
        if f.level != "info":
            print(f"  [{f.level}] {f.check} {f.doc_id}: {f.message}")
