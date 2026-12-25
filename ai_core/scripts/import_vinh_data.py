"""Nhập có chọn lọc guideline từ `vinh-data/guidelines/` vào kho RAG `ai_core/data/guidelines/` (ADR-0004).

    python scripts/import_vinh_data.py            # ghi file vào ai_core/data/guidelines/
    python scripts/import_vinh_data.py --check    # chỉ so sánh, exit 1 nếu file đã commit lệch với nguồn

Nguồn được **chốt tại commit `SOURCE_REF`** và đọc qua `git show`, không đọc thư mục `vinh-data/` hiện tại: commit
`ad5f4c8` ("Sua data") đã viết lại vinh-data (bỏ bản NCI PDQ chuyên gia, rút gọn NCCN), nên bản nhập giữ nguyên nội dung
đã eval. Muốn lấy tài liệu từ vinh-data mới → thêm `Import` riêng có duyệt (ADR-0004), không đổi `SOURCE_REF`.

Nguyên tắc (docs/adr/0004-giu-cancer-type-6-loai.md, docs/05_AGENT_RELIABILITY.md):
- ALLOWLIST tường minh: chỉ các file trong IMPORTS, không quét tự động.
- Bỏ mục chẩn đoán / triệu chứng / diễn giải kết quả (S1) theo DROP_SECTION + drop riêng từng tài liệu.
- Tài liệu cho người dân (audience: patient) phải là tiếng Việt thật; tài liệu tiếng Anh chỉ cho bác sĩ (clinician).
- Mọi file nhập đều `review_status: draft` + `origin` để truy xuất nguồn gốc; chờ bác sĩ duyệt (task #10).
- Xuất ra xác định (không có timestamp) để `--check` phát hiện lệch.

Không nhập (lý do ghi ở docs/adr/0004 và PROJECT_OVERVIEW_AND_PROGRESS.md §15): các bản `-vn` của tài liệu tiếng Anh
(chỉ ~2–10% tiếng Việt, gắn nhãn `vi` sai), USPSTF trùng với kho hiện có, QĐ 1514 (chẩn đoán/điều trị), xử trí nốt phổi
(Lung-RADS), NCI QA (trùng PDQ, nguồn gián tiếp qua dataset), NICE (theo dõi sau khi đã có kết quả), miệng/da (Grade I).
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path

import frontmatter
import yaml

AI_CORE_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = AI_CORE_DIR.parent
SOURCE_PATH = "vinh-data/guidelines"
SOURCE_REF = "861a7cd353be77f5eb4e3d4e2898ab65d0fd0e12"  # commit cuối trước ad5f4c8 còn bộ vinh-data cũ
TARGET_DIR = AI_CORE_DIR / "data" / "guidelines"


def source_available() -> bool:
    """Có đọc được commit nguồn không (clone nông / không có git → False)."""
    try:
        res = subprocess.run(
            ["git", "cat-file", "-e", f"{SOURCE_REF}^{{commit}}"], cwd=REPO_ROOT, capture_output=True, check=False
        )
    except OSError:
        return False
    return res.returncode == 0


def read_source(src: str) -> str:
    res = subprocess.run(
        ["git", "show", f"{SOURCE_REF}:{SOURCE_PATH}/{src}"], cwd=REPO_ROOT, capture_output=True, check=False
    )
    if res.returncode != 0:
        raise FileNotFoundError(f"{SOURCE_PATH}/{src} không có tại {SOURCE_REF[:7]}: {res.stderr.decode().strip()}")
    return res.stdout.decode("utf-8")

# Mục luôn bị bỏ: triệu chứng/dấu hiệu (thuộc red-flag, không phải tầm soát), chẩn đoán, diễn giải kết quả xét nghiệm,
# và phần hành chính của PDQ.
DROP_SECTION = re.compile(
    r"symptom|warning sign|diagnosis|PCA3|Methods to Improve the Performance of Serum PSA|appendix|"
    r"latest updates|about this pdq|triệu chứng|chẩn đoán|xử trí|cây quyết định|lưu đồ phân tầng",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class Import:
    src: str
    doc_id: str
    audience: str  # patient | clinician
    risk_level: str
    gender: str
    min_age: int | None = None
    max_age: int | None = None
    cancer_type: str | None = None  # ghi đè khi nguồn gán chưa đúng
    document_type: str = "guideline_summary"
    drop: tuple[str, ...] = field(default_factory=tuple)  # tên mục cần bỏ thêm (khớp chính xác)


IMPORTS: tuple[Import, ...] = (
    # ---- Tầng người dân: bản tóm tắt NCCN tiếng Việt cho nhóm NGUY CƠ CAO (Navigator chỉ dùng khi có yếu tố nguy cơ)
    Import("breast-nccn-2025-high-risk-genetic-assessment-vn.md", "breast_nccn_2025_high_risk",
           "patient", "high", "female", 25, 75),
    Import("colorectal-nccn-2025-high-risk-lynch-surveillance-vn.md", "colorectal_nccn_2025_high_risk",
           "patient", "high", "any", 10, 75),
    Import("liver-nccn-2025-surveillance-decision-tree-vn.md", "liver_nccn_2025_surveillance",
           "patient", "high", "any", 18),
    Import("prostate-nccn-2025-early-detection-vn.md", "prostate_nccn_2025_early_detection",
           "patient", "any", "male", 40, 75),
    # ---- Tầng bác sĩ: tài liệu chuyên môn tiếng Anh gốc (chỉ Clinical Copilot truy xuất)
    Import("breast-nci-pdq-breast-cancer-screening-pdq-health-professional-version-en.md", "breast_nci_2025_pdq",
           "clinician", "any", "female", document_type="evidence_summary"),
    Import("cervical-nci-pdq-cervical-cancer-screening-pdq-health-professional-version-en.md", "cervical_nci_2025_pdq",
           "clinician", "any", "female", document_type="evidence_summary"),
    Import("colorectal-nci-pdq-colorectal-cancer-screening-pdq-health-professional-version-en.md",
           "colorectal_nci_2025_pdq", "clinician", "any", "any", document_type="evidence_summary"),
    Import("liver-nci-pdq-liver-hepatocellular-cancer-screening-pdq-health-professiona-en.md", "liver_nci_2025_pdq",
           "clinician", "any", "any", document_type="evidence_summary"),
    Import("lung-nci-pdq-lung-cancer-screening-pdq-health-professional-version-en.md", "lung_nci_2025_pdq",
           "clinician", "any", "any", document_type="evidence_summary"),
    Import("prostate-nci-pdq-prostate-cancer-screening-pdq-health-professional-version-en.md", "prostate_nci_2025_pdq",
           "clinician", "any", "male", document_type="evidence_summary"),
    Import("other-uspstf-2019-brca-risk-assessment-en.md", "breast_uspstf_2019_brca",
           "clinician", "high", "female", cancer_type="breast", document_type="guideline"),
)


def _sections(body: str) -> list[tuple[str, str]]:
    out: list[tuple[str, list[str]]] = []
    for line in body.splitlines():
        if line.startswith("## "):
            out.append((line[3:].strip(), []))
        elif out:
            out[-1][1].append(line)
    return [(name, "\n".join(lines).strip()) for name, lines in out]


def _publication_date(doc_id: str) -> str | None:
    """Ngày xuất bản ghi trong `data/raw_data/**/source.yaml` của tài liệu (D1: frontmatter không được thiếu)."""
    for path in sorted((AI_CORE_DIR / "data" / "raw_data").rglob("source.yaml")):
        src = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        if src.get("guideline_doc_id") == doc_id and src.get("publication_date"):
            return str(src["publication_date"])
    return None


def build(spec: Import) -> tuple[str, list[str]]:
    """Trả (nội dung file, các mục đã bỏ)."""
    post = frontmatter.loads(read_source(spec.src))
    src = post.metadata
    kept: list[str] = []
    dropped: list[str] = []
    seen: set[str] = set()
    for name, text in _sections(post.content):
        if name in spec.drop or DROP_SECTION.search(name):
            dropped.append(name)
            continue
        if not text or name in seen:  # PDQ lặp heading → giữ lần đầu, tránh chunk trùng
            continue
        seen.add(name)
        kept.append(f"## {name}\n{text}")
    meta = {
        "cancer_type": spec.cancer_type or src["cancer_type"],
        "source": str(src["source"]).replace("\n", " "),
        "url": str(src["url"]).split(" ")[0],
        "gender": spec.gender,
        **({"min_age": spec.min_age} if spec.min_age is not None else {}),
        **({"max_age": spec.max_age} if spec.max_age is not None else {}),
        "risk_level": spec.risk_level,
        "language": "vi" if spec.audience == "patient" else "en",
        "audience": spec.audience,
        "jurisdiction": "US",
        **({"publication_date": d} if (d := _publication_date(spec.doc_id)) else {}),
        "document_type": spec.document_type,
        "review_status": "draft",
        "origin": f"{SOURCE_PATH}/{spec.src}@{SOURCE_REF[:7]}",
        # Ghi chú đặt trong frontmatter: dòng nào trước heading đầu tiên sẽ thành mục "intro" và bị chunk/trích dẫn.
        "generated_by": "ai_core/scripts/import_vinh_data.py (không sửa tay; sửa nguồn hoặc IMPORTS rồi chạy lại)",
    }
    if meta["language"] != src.get("language"):
        raise ValueError(f"{spec.src}: ngôn ngữ nguồn {src.get('language')!r} khác ngôn ngữ đích {meta['language']!r}")
    header = yaml.safe_dump(meta, allow_unicode=True, sort_keys=False, width=1000)
    return f"---\n{header}---\n\n" + "\n\n".join(kept) + "\n", dropped


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true", help="chỉ kiểm tra file đã commit khớp với nguồn")
    args = parser.parse_args()
    if not source_available():
        msg = f"Không đọc được commit nguồn {SOURCE_REF[:7]} (clone nông? chạy `git fetch --unshallow`)"
        print(msg, file=sys.stderr)
        return 2
    drift = 0
    for spec in IMPORTS:
        content, dropped = build(spec)
        target = TARGET_DIR / f"{spec.doc_id}.md"
        if args.check:
            if not target.exists() or target.read_text(encoding="utf-8") != content:
                print(f"LỆCH  {target.name}")
                drift += 1
            continue
        target.write_text(content, encoding="utf-8", newline="\n")
        print(f"ghi   {target.name:42} bỏ mục: {', '.join(dropped) or '—'}")
    return 1 if drift else 0


if __name__ == "__main__":
    raise SystemExit(main())
