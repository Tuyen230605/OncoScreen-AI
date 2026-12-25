"""Kho guideline đã biên tập: đọc Markdown + frontmatter, chia chunk theo cấu trúc, tra nguồn theo doc_id.

Dùng chung cho ingest (Chroma), tìm kiếm từ khoá (BM25), bộ luật tầm soát và nội dung giáo dục để mọi nơi
trích dẫn cùng một doc_id/section.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Literal

import frontmatter

from ai_core.config import DATA_DIR
from ai_core.guardrails.injection import sanitize_text
from ai_core.schemas import Source

logger = logging.getLogger(__name__)

MAX_CHUNK_WORDS = 400
CHUNK_OVERLAP_WORDS = 40
REQUIRED_META = {"cancer_type", "source", "url", "gender", "risk_level", "language"}
AUDIENCES = {"patient", "clinician", "any"}  # không khai báo = "any" (dùng cho cả người dân và bác sĩ)
# editor: bản biên tập của nhóm · source_excerpt: trích nguyên văn văn bản gốc · ai_summary: bản tóm tắt do AI soạn
AUTHORED_BY = {"editor", "source_excerpt", "ai_summary"}
AI_SUMMARY_NOTICE = "bản tóm tắt tham khảo do AI biên soạn, chưa được bác sĩ thẩm định"


def display_title(meta: dict, fallback: str = "") -> str:
    """Tiêu đề nguồn hiển thị cho người dùng. Bản do AI soạn luôn kèm cảnh báo (không có bác sĩ duyệt nội dung).

    Chỉ dùng khi tạo `Source`; KHÔNG đưa vào văn bản được đánh chỉ mục (header chunk) để không làm nhiễu tìm kiếm.
    """
    title = str(meta.get("source", fallback))
    return f"{title} ({AI_SUMMARY_NOTICE})" if meta.get("authored_by") == "ai_summary" else title


def review_status_of(meta: dict) -> Literal["draft", "reviewed"]:
    """E4: chỉ `review_status: reviewed` trong frontmatter là đã duyệt; thiếu hoặc giá trị khác → `draft` (an toàn)."""
    return "reviewed" if meta.get("review_status") == "reviewed" else "draft"


@dataclass(frozen=True)
class GuidelineDoc:
    doc_id: str
    meta: dict
    sections: dict[str, str] = field(default_factory=dict)
    # S1: các dòng bị bỏ khi nạp vì có dấu hiệu chỉ dẫn cho AI: [(lý do, dòng)]
    injection_removed: list[tuple[str, str]] = field(default_factory=list)

    @property
    def title(self) -> str:
        return str(self.meta.get("source", self.doc_id))


@dataclass(frozen=True)
class Chunk:
    id: str
    doc_id: str
    section: str
    text: str  # có header ngữ cảnh "<nguồn> — <mục>" để embedding/BM25 hiểu chunk thuộc tài liệu nào
    content: str  # nội dung gốc để trích dẫn
    meta: dict


def chunk_markdown(doc_id: str, meta: dict, body: str) -> list[tuple[str, str, dict]]:
    """Trả list (chunk_id, text, metadata): chia theo heading `## `, mục dài chia tiếp có overlap."""
    chunks: list[tuple[str, str, dict]] = []
    section = "intro"
    buf: list[str] = []

    def flush() -> None:
        content = "\n".join(buf).strip()
        if not content:
            return
        words = content.split()
        if len(words) <= MAX_CHUNK_WORDS:
            chunks.append((f"{doc_id}::{len(chunks)}", content, {**meta, "doc_id": doc_id, "section": section}))
            return
        step = MAX_CHUNK_WORDS - CHUNK_OVERLAP_WORDS
        for start in range(0, len(words), step):
            part = " ".join(words[start : start + MAX_CHUNK_WORDS])
            if start:
                part = f"## {section}\n{part}"
            chunks.append((f"{doc_id}::{len(chunks)}", part, {**meta, "doc_id": doc_id, "section": section}))
            if start + MAX_CHUNK_WORDS >= len(words):
                break

    for line in body.splitlines():
        if line.startswith("## "):
            flush()
            buf = []
            section = line[3:].strip()
        buf.append(line)
    flush()
    return chunks


def validate_metadata(path: Path, raw: dict) -> dict:
    missing = [key for key in REQUIRED_META if not raw.get(key)]
    if missing:
        raise ValueError(f"{path}: thiếu metadata {', '.join(sorted(missing))}")
    if raw["gender"] not in {"female", "male", "any"}:
        raise ValueError(f"{path}: gender không hợp lệ")
    if raw["risk_level"] not in {"average", "elevated", "high", "any"}:
        raise ValueError(f"{path}: risk_level không hợp lệ")
    if raw.get("authored_by", "editor") not in AUTHORED_BY:
        raise ValueError(f"{path}: authored_by không hợp lệ")
    if raw.get("authored_by") == "ai_summary" and raw.get("review_status") != "draft":
        raise ValueError(f"{path}: bản do AI soạn phải giữ review_status: draft cho tới khi có bác sĩ duyệt")
    audience = raw.get("audience", "any")
    if audience not in AUDIENCES:
        raise ValueError(f"{path}: audience không hợp lệ")
    if audience != "clinician" and raw["language"] != "vi":
        # Nội dung cho người dân phải bằng tiếng Việt; tài liệu ngoại ngữ chỉ dành cho bác sĩ (Copilot).
        raise ValueError(f"{path}: tài liệu không phải tiếng Việt phải có audience: clinician")
    if "min_age" in raw and "max_age" in raw and int(raw["min_age"]) > int(raw["max_age"]):
        raise ValueError(f"{path}: min_age lớn hơn max_age")
    return {k: (v if isinstance(v, (str, int, float, bool)) else str(v)) for k, v in raw.items() if v is not None}


def _sections(body: str) -> dict[str, str]:
    out: dict[str, str] = {}
    current = "intro"
    for line in body.splitlines():
        if line.startswith("## "):
            current = line[3:].strip()
            out[current] = ""
            continue
        out[current] = (out.get(current, "") + "\n" + line).strip()
    return {name: text for name, text in out.items() if text}


@lru_cache(maxsize=4)
def load_docs(guidelines_dir: Path | None = None) -> dict[str, GuidelineDoc]:
    guidelines_dir = guidelines_dir or DATA_DIR / "guidelines"
    docs: dict[str, GuidelineDoc] = {}
    for path in sorted(guidelines_dir.glob("*.md")):
        if path.name.lower() == "readme.md":
            continue
        post = frontmatter.load(path, encoding="utf-8")
        meta = validate_metadata(path, post.metadata)
        # S1: tài liệu là DỮ LIỆU — dòng có dấu hiệu chỉ dẫn cho AI bị bỏ khi nạp, ghi log lỗi; ingest dừng hẳn.
        body, removed = sanitize_text(post.content)
        for reason, line in removed:
            logger.error("guideline_injection_removed doc_id=%s reason=%s line=%r", path.stem, reason, line[:120])
        docs[path.stem] = GuidelineDoc(
            doc_id=path.stem, meta=meta, sections=_sections(body), injection_removed=removed
        )
    return docs


@lru_cache(maxsize=4)
def load_chunks(guidelines_dir: Path | None = None) -> tuple[Chunk, ...]:
    out: list[Chunk] = []
    for doc in load_docs(guidelines_dir).values():
        body = "\n\n".join(f"## {name}\n{text}" for name, text in doc.sections.items())
        for chunk_id, content, meta in chunk_markdown(doc.doc_id, doc.meta, body):
            header = f"{doc.title} — {meta['section']}"
            out.append(
                Chunk(
                    id=chunk_id,
                    doc_id=doc.doc_id,
                    section=meta["section"],
                    text=f"{header}\n{content}",
                    content=content,
                    meta=meta,
                )
            )
    return tuple(out)


def source_for(
    doc_id: str, section: str | None = None, max_chars: int | None = 800, *, extra_sections: tuple[str, ...] = ()
) -> Source:
    """Nguồn trích dẫn cho một mục guideline; KeyError nếu doc/section không tồn tại (bộ luật cấu hình sai).

    `extra_sections`: mục khác của CÙNG tài liệu, nối vào cùng một Source (nơi dùng gom nguồn theo doc_id, nên hai
    Source cùng doc_id sẽ ghi đè nhau). `max_chars` áp cho TỪNG mục, để mục phụ không bị cắt mất khi mục chính dài;
    None = lấy trọn mục (luật tầm soát: đoạn trích phải chứng minh được phương pháp, chu kỳ, nhóm nguy cơ).
    """
    doc = load_docs()[doc_id]
    if section is None:
        section = next(iter(doc.sections))
    text = "\n\n".join(
        [doc.sections[section][:max_chars], *(f"{name}:\n{doc.sections[name][:max_chars]}" for name in extra_sections)]
    )
    section = "; ".join([section, *extra_sections])
    return Source(
        doc_id=doc_id, title=display_title(doc.meta, doc_id), section=section, excerpt=text,
        url=doc.meta.get("url"), review_status=review_status_of(doc.meta),
    )


def review_status_for(doc_id: str) -> Literal["draft", "reviewed"] | None:
    """Trạng thái duyệt theo kho hiện tại; None với nguồn hồ sơ `record:` hoặc doc_id không có trong kho."""
    doc = load_docs().get(doc_id)
    return review_status_of(doc.meta) if doc else None
