"""Ingest guideline đã biên tập: Markdown → chunk có header ngữ cảnh → Chroma (vector)."""

from __future__ import annotations

from pathlib import Path

import chromadb

from ai_core.config import settings
from ai_core.rag.corpus import chunk_markdown, load_chunks, load_docs, validate_metadata
from ai_core.rag.embeddings import get_embedding_function
from ai_core.versions import GUIDELINES_DIR, versions, write_index_manifest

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
    # S1: không nạp vào vector store một kho có tài liệu chứa chỉ dẫn cho AI — sửa tài liệu nguồn trước.
    findings = [
        f"{doc.doc_id}: {reason}: {line.strip()[:80]}"
        for doc in load_docs(guidelines_dir).values()
        for reason, line in doc.injection_removed
    ]
    if findings:
        raise ValueError("Tài liệu có dấu hiệu chỉ dẫn cho AI (prompt injection):\n" + "\n".join(findings))
    chunks = load_chunks(guidelines_dir)
    if not chunks:
        return 0
    col = get_collection(reset=reset)
    col.upsert(ids=[c.id for c in chunks], documents=[c.text for c in chunks], metadatas=[c.meta for c in chunks])
    reset_caches()  # collection vừa được tạo lại (reset) → bỏ handle cũ
    # Manifest cạnh vector store: index dựng từ kho nào, model embedding nào (versions.index_version / index_stale).
    write_index_manifest(
        settings.vector_store_dir, chunk_count=len(chunks), guidelines_dir=guidelines_dir or GUIDELINES_DIR
    )
    versions.cache_clear()
    return len(chunks)
