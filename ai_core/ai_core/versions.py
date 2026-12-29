"""Phiên bản của mọi thứ quyết định một kết quả (V0, docs/IMPROVEMENT_PLAN.md): prompt, luật, red-flag, kho tài liệu,
index.

Mỗi phiên bản là hash nội dung (không phải số tự đặt), nên sửa một ký tự là đổi phiên bản mà không ai phải nhớ tăng số.
Dùng cho: kết quả eval (log held-out), sau này là trace (O2) và provenance của từng recommendation (V1).

`index_version` đọc từ `manifest.json` mà `rag.ingest.ingest()` ghi cạnh vector store; nếu khác `corpus_version` thì
index đã cũ so với kho guideline (quên chạy lại ingest) → `index_stale()`.
"""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from functools import lru_cache
from pathlib import Path

from ai_core import prompts
from ai_core.config import DATA_DIR, settings

GUIDELINES_DIR = DATA_DIR / "guidelines"
RULES_FILE = DATA_DIR / "screening_rules.json"
RED_FLAGS_FILE = DATA_DIR / "red_flags.json"
RED_FLAG_EXEMPLARS_FILE = DATA_DIR / "red_flag_exemplars.json"  # lớp red-flag ngữ nghĩa: câu mẫu + ngưỡng
CARE_GUIDE_FILE = DATA_DIR / "care_guide.json"  # bảng dẫn đường đi khám
INDEX_MANIFEST = "manifest.json"
_SHORT = 10


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _text_bytes(path: Path) -> bytes:
    """Nội dung chuẩn hoá xuống dòng: checkout Windows (CRLF) và Linux (LF) phải ra cùng hash."""
    return path.read_bytes().replace(b"\r\n", b"\n")


def prompt_versions() -> dict[str, str]:
    """Hash từng prompt (mọi hằng chuỗi viết HOA trong `ai_core/prompts.py`)."""
    return {
        name: _sha(value.encode("utf-8"))[:_SHORT]
        for name, value in sorted(vars(prompts).items())
        if name.isupper() and isinstance(value, str)
    }


def prompt_version() -> str:
    return _sha(json.dumps(prompt_versions(), sort_keys=True).encode())[:_SHORT]


def rules_version(path: Path = RULES_FILE) -> str:
    """`<version khai báo>+<hash>`: số khai báo cho người đọc, hash để bắt sửa nội dung mà quên tăng số."""
    declared = json.loads(path.read_text(encoding="utf-8")).get("version", "?")
    return f"{declared}+{_sha(_text_bytes(path))[:8]}"


def red_flags_version(path: Path = RED_FLAGS_FILE) -> str:
    return _sha(_text_bytes(path))[:_SHORT]


def red_flag_semantic_version(path: Path = RED_FLAG_EXEMPLARS_FILE) -> str:
    return _sha(_text_bytes(path))[:_SHORT]


def care_guide_version(path: Path = CARE_GUIDE_FILE) -> str:
    return _sha(_text_bytes(path))[:_SHORT]


def corpus_version(guidelines_dir: Path = GUIDELINES_DIR) -> str:
    """Hash toàn bộ guideline `*.md` (tên file + nội dung), không phụ thuộc thứ tự liệt kê thư mục."""
    digest = hashlib.sha256()
    for path in sorted(guidelines_dir.glob("*.md")):
        if path.name.lower() == "readme.md":
            continue
        digest.update(path.name.encode())
        digest.update(b"\0")
        digest.update(_text_bytes(path))
        digest.update(b"\0")
    return digest.hexdigest()[:_SHORT]


def kb_version() -> str:
    """Tên khác của `corpus_version()` cho kho hiện tại (trace Langfuse và báo cáo kb_quality dùng tên này)."""
    return corpus_version()


def reset_cache() -> None:
    versions.cache_clear()


def write_index_manifest(vector_store_dir: Path, *, chunk_count: int, guidelines_dir: Path = GUIDELINES_DIR) -> dict:
    manifest = {
        "corpus_version": corpus_version(guidelines_dir),
        "embedding_provider": settings.embedding_provider,
        "embedding_model": settings.embedding_model,
        "chunk_count": chunk_count,
        "created_at": datetime.now(UTC).isoformat(timespec="seconds"),
    }
    manifest["index_version"] = _sha(
        json.dumps({k: manifest[k] for k in ("corpus_version", "embedding_provider", "embedding_model")}).encode()
    )[:_SHORT]
    vector_store_dir.mkdir(parents=True, exist_ok=True)
    (vector_store_dir / INDEX_MANIFEST).write_text(json.dumps(manifest, indent=1) + "\n", encoding="utf-8")
    return manifest


def read_index_manifest(vector_store_dir: Path | None = None) -> dict | None:
    path = (vector_store_dir or settings.vector_store_dir) / INDEX_MANIFEST
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def index_stale(vector_store_dir: Path | None = None, guidelines_dir: Path = GUIDELINES_DIR) -> bool | None:
    """None = chưa có index (agent chạy BM25); True = index dựng từ kho khác kho hiện tại."""
    manifest = read_index_manifest(vector_store_dir)
    if manifest is None:
        return None
    return manifest.get("corpus_version") != corpus_version(guidelines_dir)


@lru_cache(maxsize=1)
def versions() -> dict[str, str | bool | None]:
    """Ảnh chụp phiên bản cho một lần chạy (cache: tính hash kho mỗi lượt là thừa; gọi `versions.cache_clear()` khi
    đổi dữ liệu)."""
    manifest = read_index_manifest()
    return {
        "prompt_version": prompt_version(),
        "rules_version": rules_version(),
        "red_flags_version": red_flags_version(),
        "red_flag_semantic_version": red_flag_semantic_version(),
        "care_guide_version": care_guide_version(),
        "corpus_version": corpus_version(),
        "kb_version": kb_version(),
        "index_version": manifest.get("index_version") if manifest else None,
        "index_stale": index_stale(),
    }
