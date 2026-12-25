"""Ingest guideline đã biên tập: Markdown → chunk có header ngữ cảnh → Chroma (vector)."""

from __future__ import annotations

from pathlib import Path

import chromadb

from ai_core.config import settings
from ai_core.rag.corpus import chunk_markdown, load_chunks, load_docs, validate_metadata
from ai_core.rag.embeddings import get_embedding_function

__all__ = ["COLLECTION", "chunk_markdown", "get_collection", "ingest", "validate_metadata"]

COLLECTION = "guidelines"


def get_collection(reset: bool = False):
    client = chromadb.PersistentClient(path=str(settings.vector_store_dir))
    if reset:
        try:
            client.delete_collection(COLLECTION)
        except Exception:  # noqa: BLE001
            pass
    return client.get_or_create_collection(COLLECTION, embedding_function=get_embedding_function())


def ingest(guidelines_dir: Path | None = None, reset: bool = False) -> int:
    from ai_core.rag.retriever import reset_caches

    load_docs.cache_clear()
    load_chunks.cache_clear()
    reset_caches()
    chunks = load_chunks(guidelines_dir)
    if not chunks:
        return 0
    col = get_collection(reset=reset)
    col.upsert(ids=[c.id for c in chunks], documents=[c.text for c in chunks], metadatas=[c.meta for c in chunks])
    reset_caches()  # collection vừa được tạo lại (reset) → bỏ handle cũ
    if guidelines_dir is None:
        write_manifest(len(chunks))
    return len(chunks)


def write_manifest(chunk_count: int) -> Path:
    """Phiên bản index: index được dựng từ bản kho nào, model embedding nào → phát hiện index cũ (data-quality)."""
    import json
    from datetime import UTC, datetime

    from ai_core.versions import kb_version, reset_cache

    reset_cache()
    path = Path(settings.vector_store_dir) / "index_manifest.json"
    path.write_text(
        json.dumps(
            {
                "kb_version": kb_version(),
                "chunks": chunk_count,
                "embedding_provider": settings.embedding_provider,
                "embedding_model": settings.embedding_model,
                "built_at": datetime.now(UTC).isoformat(timespec="seconds"),
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    return path
