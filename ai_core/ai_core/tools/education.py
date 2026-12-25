"""Nội dung giáo dục chỉ lấy từ bản Markdown guideline đã biên tập."""

from __future__ import annotations

import json
from functools import lru_cache

from ai_core.config import DATA_DIR
from ai_core.rag.corpus import display_title, load_docs, review_status_of
from ai_core.schemas import CancerType, EducationContent, Source
from ai_core.tools.eligibility import LABEL_VI


@lru_cache(maxsize=1)
def _warning_signs() -> list[str]:
    raw = json.loads((DATA_DIR / "red_flags.json").read_text(encoding="utf-8"))
    return [f"{r['symptom']}: {r['advice']}" for r in raw]


def get_education_content(cancer_type: CancerType) -> EducationContent:
    sources: list[Source] = []
    sections: list[str] = []
    # Khuyến nghị chung trước, tài liệu cho nhóm nguy cơ cao sau (người đọc phần lớn thuộc nhóm nguy cơ trung bình).
    for doc in sorted(load_docs().values(), key=lambda d: d.meta.get("risk_level") == "high"):
        if doc.meta.get("cancer_type") != cancer_type.value or doc.meta.get("audience") == "clinician":
            continue  # trang giáo dục dành cho người dân: bỏ tài liệu chuyên môn (thường bằng tiếng Anh)
        first = next(iter(doc.sections))
        sources.append(
            Source(
                doc_id=doc.doc_id,
                title=display_title(doc.meta, doc.doc_id),
                section=first,
                excerpt=doc.sections[first][:500],
                url=doc.meta.get("url"),
                review_status=review_status_of(doc.meta),
            )
        )
        body_parts = "\n\n".join(f"**{name}.** {text}" for name, text in doc.sections.items())
        sections.append(f"### {display_title(doc.meta, doc.doc_id)}\n{body_parts}")
    body = (
        "\n\n".join(sections) if sections else "Chưa có tài liệu phù hợp để cung cấp nội dung giáo dục cho chủ đề này."
    )
    return EducationContent(
        cancer_type=cancer_type,
        title=f"Tầm soát {LABEL_VI[cancer_type]}",
        warning_signs=_warning_signs(),
        prevention_tips=[],
        body_md=body,
        sources=sources,
    )
