"""Hybrid retriever: lọc metadata → BM25 (từ khoá) + vector (Chroma) → Reciprocal Rank Fusion → list[Source].

Vector store là tuỳ chọn: thiếu index/embedding thì tự hạ cấp về BM25 trên cùng kho chunk (graceful degradation),
trace ghi `mode=lexical` để quan sát được.
"""

from __future__ import annotations

import logging
import threading
from collections import OrderedDict
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from functools import lru_cache

from ai_core.config import settings
from ai_core.rag.corpus import Chunk, display_title, load_chunks, review_status_of
from ai_core.rag.lexical import BM25, tokenize
from ai_core.schemas import CancerType, Gender, Source

logger = logging.getLogger(__name__)
# RRF có trọng số, chọn theo `cli eval-retrieval --dense` (132 ca, 29/11/2026). Với k=60 và trọng số ngang nhau, chênh
# lệch giữa hạng 1 và hạng 2 của BM25 (1/61 − 1/62) nhỏ hơn mọi đóng góp của vector, nên tài liệu đúng mà embedding
# không tìm thấy (văn bản Bộ Y tế, NCCN nguy cơ cao) bị các tài liệu "cả hai cùng thấy" đẩy ra khỏi top-k:
# Hit@3 86%, độ phủ 92% (BM25 riêng: 100%, 95%). k nhỏ giữ thứ tự BM25, vector chỉ nâng tài liệu khi BM25 không chắc.
# Vùng an toàn đo được: k ≤ 5 và DENSE_WEIGHT ≤ 0.5 (Hit@3 100%, không hỏng ca nào so với BM25); k=8 hoặc w=0.6 đã hỏng.
# Chọn điểm giữa vùng: Hit@3 100%, độ phủ 97,2%.
RRF_K = 3
DENSE_WEIGHT = 0.4
BM25_CACHE_SIZE = 32  # số tổ hợp bộ lọc (giới × tuổi × đối tượng × nguy cơ) giữ chỉ mục BM25 sẵn

# Chỉ mục BM25 dựng một lần cho mỗi "pool" chunk sau lọc metadata, thay vì dựng lại ở mọi truy vấn.
# Khoá gồm (chunk.id, hash(text)) nên đổi nội dung kho (ingest, test dùng thư mục tạm) không dùng nhầm chỉ mục cũ.
_bm25_cache: OrderedDict[tuple, BM25] = OrderedDict()
_token_cache: dict[tuple[str, int], list[str]] = {}
_cache_lock = threading.Lock()


def _chunk_tokens(chunk: Chunk) -> list[str]:
    key = (chunk.id, hash(chunk.text))
    tokens = _token_cache.get(key)
    if tokens is None:
        tokens = tokenize(chunk.text)
        _token_cache[key] = tokens
    return tokens


def _bm25_for(pool: list[Chunk]) -> BM25:
    key = tuple((c.id, hash(c.text)) for c in pool)
    with _cache_lock:
        index = _bm25_cache.get(key)
        if index is not None:
            _bm25_cache.move_to_end(key)
            return index
    index = BM25([_chunk_tokens(c) for c in pool])
    with _cache_lock:
        _bm25_cache[key] = index
        while len(_bm25_cache) > BM25_CACHE_SIZE:
            _bm25_cache.popitem(last=False)
    return index


def reset_caches() -> None:
    """Gọi sau khi kho guideline/vector store thay đổi (ingest)."""
    with _cache_lock:
        _bm25_cache.clear()
        _token_cache.clear()
    _collection.cache_clear()


RERANK_CANDIDATES = 4  # số ứng viên đưa vào cross-encoder = k × hệ số (sau RRF)

# Ablation (chỉ dùng trong benchmark): ép chế độ truy xuất / tham số RRF cho lời gọi hiện tại.
# mode: "bm25" (chỉ từ khoá) | "dense" (chỉ vector) | "hybrid" (mặc định). Không có giá trị → hành vi production.
_ABLATION: ContextVar[dict | None] = ContextVar("ai_core_retrieval_ablation", default=None)


@contextmanager
def retrieval_config(mode: str = "hybrid", rrf_k: int = RRF_K, dense_weight: float = DENSE_WEIGHT) -> Iterator[None]:
    if mode not in {"bm25", "dense", "hybrid"}:
        raise ValueError(f"mode không hợp lệ: {mode}")
    token = _ABLATION.set({"mode": mode, "rrf_k": rrf_k, "dense_weight": dense_weight})
    try:
        yield
    finally:
        _ABLATION.reset(token)


@dataclass
class RetrievalResult:
    sources: list[Source]
    mode: str  # hybrid | lexical | empty
    dense_status: str  # ok | skipped | unavailable
    rerank_status: str = "skipped"  # ok | skipped | unavailable | error
    top_score: float | None = None  # điểm cross-encoder cao nhất (None khi không rerank)
    below_threshold: int = 0  # số ứng viên bị bỏ vì dưới ngưỡng liên quan


def rrf(rankings: list[list[str]], k: int = RRF_K, weights: list[float] | None = None) -> dict[str, float]:
    """Reciprocal Rank Fusion có trọng số: score(d) = Σ w_r / (k + rank_r(d)); mặc định mọi danh sách trọng số 1."""
    weights = weights or [1.0] * len(rankings)
    fused: dict[str, float] = {}
    for ranking, weight in zip(rankings, weights, strict=True):
        for rank, item in enumerate(ranking, start=1):
            fused[item] = fused.get(item, 0.0) + weight / (k + rank)
    return fused


def _age_applies(meta: dict, age: int) -> bool:
    return int(meta.get("min_age", 0)) <= age <= int(meta.get("max_age", 120))


def doc_meta(doc_id: str) -> dict | None:
    return next((c.meta for c in load_chunks() if c.doc_id == doc_id), None)


def excluded_by_age(doc_id: str, age: int) -> bool:
    """True nếu guideline `doc_id` tồn tại nhưng nằm ngoài khoảng tuổi áp dụng."""
    meta = doc_meta(doc_id)
    return meta is not None and not _age_applies(meta, age)


def _matches(
    chunk: Chunk,
    gender: Gender | None,
    age: int | None,
    cancer_types: set[CancerType] | None,
    audiences: set[str] | None = None,
    risk_levels: set[str] | None = None,
    exclude_types: set[str] | None = None,
) -> bool:
    meta = chunk.meta
    if exclude_types and meta.get("document_type") in exclude_types:
        return False
    if gender is not None and meta.get("gender") not in {gender.value, "any"}:
        return False
    if age is not None and not _age_applies(meta, age):
        return False
    if cancer_types and meta.get("cancer_type") not in {c.value for c in cancer_types} | {"other"}:
        return False
    if audiences and meta.get("audience", "any") not in audiences | {"any"}:
        return False
    if risk_levels and meta.get("risk_level") not in risk_levels | {"any"}:
        return False
    return True


def is_recommendation(meta: dict | None) -> bool:
    """Guideline/khuyến nghị (nguồn của mốc tầm soát), khác bài giáo dục về cách làm/chuẩn bị/tác hại."""
    return bool(meta) and meta.get("document_type") != "patient_education"


def recommendation_first(sources: list[Source]) -> list[Source]:
    """Khuyến nghị trước, giải thích sau: guideline liên quan nhất đứng đầu, bài giáo dục liên quan nhất đứng thứ hai,
    phần còn lại giữ thứ hạng truy xuất. Tránh bài giáo dục nhiều từ khoá chiếm chỗ guideline ở câu hỏi "khi nào".

    Ưu tiên nguồn Việt Nam: nếu trong kết quả có guideline `jurisdiction: VN` cùng loại ung thư với guideline
    đứng đầu thì guideline Việt Nam lên đầu (luật vú/gan theo Bộ Y tế — tránh nguồn nước ngoài mâu thuẫn đứng trước).
    """
    recs = [s for s in sources if is_recommendation(doc_meta(s.doc_id))]
    # Guideline của một loại ung thư cụ thể đứng trước tài liệu tổng quan ("other") khi cả hai cùng khớp.
    specific = [s for s in recs if (doc_meta(s.doc_id) or {}).get("cancer_type") != "other"]
    rec = (specific or recs or [None])[0]
    if rec is not None and (doc_meta(rec.doc_id) or {}).get("risk_level") != "high":
        # Chỉ thay guideline nước ngoài cho cùng nhóm nguy cơ (tránh hai lịch mâu thuẫn); tài liệu cho nhóm nguy cơ
        # cao (vd. NCCN BRCA/Lynch) giữ nguyên vì trả lời câu hỏi khác.
        top_type = (doc_meta(rec.doc_id) or {}).get("cancer_type")
        rec = next(
            (s for s in recs if (m := doc_meta(s.doc_id) or {}).get("jurisdiction") == "VN"
             and m.get("cancer_type") == top_type),
            rec,
        )
    edu = next((s for s in sources if not is_recommendation(doc_meta(s.doc_id))), None)
    head = [x for x in (rec, edu) if x is not None]
    if not head:
        return sources
    return head + [s for s in sources if all(s is not h for h in head)]


def has_guideline(
    cancer_type: str, *, gender: Gender | None, audiences: set[str] | None, risk_levels: set[str] | None
) -> bool:
    """Kho có ít nhất một guideline (không phải bài giáo dục) của `cancer_type` khớp giới/đối tượng/nhóm nguy cơ."""
    return any(
        c.meta.get("cancer_type") == cancer_type
        and is_recommendation(c.meta)
        and _matches(c, gender, None, None, audiences, risk_levels)
        for c in load_chunks()
    )


def gender_filter(gender: Gender | None) -> Gender | None:
    """Chỉ lọc theo giới khi biết rõ nam/nữ; `other` không loại nguồn nào (tránh bỏ sót nguồn áp dụng được)."""
    return gender if gender in {Gender.female, Gender.male} else None


@lru_cache(maxsize=4)
def _collection(path: str):
    """Mở Chroma một lần cho mỗi thư mục (trước đây mở PersistentClient ở mọi truy vấn).

    Lỗi (chưa ingest) không được cache, nên ingest xong là truy vấn kế tiếp dùng được ngay.
    """
    import chromadb

    from ai_core.rag.embeddings import get_embedding_function
    from ai_core.rag.ingest import COLLECTION

    client = chromadb.PersistentClient(path=path)
    if COLLECTION not in {c.name for c in client.list_collections()}:
        raise LookupError("collection chưa được ingest")
    return client.get_collection(COLLECTION, embedding_function=get_embedding_function())


_collection_lock = threading.Lock()


def _dense_ids(query: str, gender: Gender | None, n: int) -> list[str]:
    # Trace LLM thật chạy song song (18/12/2026): nhiều luồng cùng mở Chroma + nạp model embedding lần đầu → các
    # truy vấn đầu lỗi, rơi về BM25 (`dense=unavailable`). Khoá để chỉ một luồng khởi tạo; lần sau lấy từ cache.
    with _collection_lock:
        col = _collection(str(settings.vector_store_dir))
    count = col.count()
    if count == 0:
        raise LookupError("collection rỗng")
    where = {"$or": [{"gender": gender.value}, {"gender": "any"}]} if gender else None
    res = col.query(query_texts=[query], n_results=min(count, n), where=where)
    return list(res["ids"][0])


def retrieve(
    query: str,
    *,
    gender: Gender | None = None,
    age: int | None = None,
    cancer_types: set[CancerType] | None = None,
    audiences: set[str] | None = None,
    risk_levels: set[str] | None = None,
    exclude_types: set[str] | None = None,
    k: int | None = None,
    dense: bool = True,
    prefer_recommendation: bool = True,
    rerank: bool = True,
    threshold: float | None = None,
) -> RetrievalResult:
    """`audiences`: chỉ lấy tài liệu cho đối tượng này (+ `any`), vd. Navigator chỉ {"patient"}.
    `risk_levels`: chỉ lấy tài liệu thuộc nhóm nguy cơ này (+ `any`). None = không lọc.
    `exclude_types`: bỏ các `document_type` này, vd. Copilot bỏ bài giáo dục cho người dân.
    `prefer_recommendation`: xếp guideline lên đầu (câu hỏi "khi nào/có nên"); False giữ thứ hạng liên quan (câu hỏi
    về cách làm/chuẩn bị/tác hại cần bài giải thích đứng đầu)."""
    k = k or settings.rag_top_k
    pool = [c for c in load_chunks() if _matches(c, gender, age, cancer_types, audiences, risk_levels, exclude_types)]
    if not pool or not query.strip():
        return RetrievalResult(sources=[], mode="empty", dense_status="skipped")
    by_id = {c.id: c for c in pool}

    ablation = _ABLATION.get() or {}
    mode_override = ablation.get("mode")
    scores = _bm25_for(pool).scores(tokenize(query))
    lexical = [c.id for c, s in sorted(zip(pool, scores, strict=True), key=lambda x: -x[1]) if s > 0][: k * 3]
    if mode_override == "dense":
        lexical = []
    if mode_override == "bm25":
        dense = False
    elif mode_override in {"dense", "hybrid"}:
        dense = True

    dense_ids: list[str] = []
    dense_status = "skipped"
    if dense:
        try:
            dense_ids = [i for i in _dense_ids(query, gender, k * 4) if i in by_id]
            dense_status = "ok"
        except Exception as exc:  # noqa: BLE001 — thiếu index/model: vẫn trả kết quả từ khoá
            logger.info("dense_retrieval_unavailable error_type=%s", type(exc).__name__)
            dense_status = "unavailable"

    rrf_k = ablation.get("rrf_k", RRF_K)
    weight = ablation.get("dense_weight", DENSE_WEIGHT)
    fused = rrf([lexical, dense_ids], k=rrf_k, weights=[1.0, weight]) if dense_ids else rrf([lexical], k=rrf_k)
    ranked = sorted(fused, key=lambda cid: -fused[cid])
    ranked, rerank_status, top_score, dropped = _rerank(query, ranked, by_id, k, rerank, threshold)
    sources: list[Source] = []
    seen: set[tuple[str, str]] = set()
    for cid in ranked:
        chunk = by_id[cid]
        key = (chunk.doc_id, chunk.section)
        if key in seen:
            continue
        seen.add(key)
        sources.append(
            Source(
                doc_id=chunk.doc_id,
                title=display_title(chunk.meta, chunk.doc_id),
                section=chunk.section,
                excerpt=chunk.content[:800],
                url=chunk.meta.get("url"),
                review_status=review_status_of(chunk.meta),
            )
        )
        if len(sources) >= k:
            break
    if prefer_recommendation:
        sources = recommendation_first(sources)
    mode = "empty" if not sources else ("hybrid" if dense_ids else "lexical")
    return RetrievalResult(
        sources=sources,
        mode=mode,
        dense_status=dense_status,
        rerank_status=rerank_status,
        top_score=top_score,
        below_threshold=dropped,
    )


def _rerank(
    query: str, ranked: list[str], by_id: dict[str, Chunk], k: int, enabled: bool, threshold: float | None
) -> tuple[list[str], str, float | None, int]:
    """Cross-encoder chấm top ứng viên RRF, bỏ ứng viên dưới ngưỡng, xếp theo điểm. Không có model → giữ nguyên."""
    if not enabled or not ranked or settings.rerank.lower() == "off":
        return ranked, "skipped", None, 0
    from ai_core.rag import rerank

    scorer = rerank.get_scorer()  # RERANK=on mà thiếu model → RuntimeError (cấu hình sai phải lộ ra)
    if scorer is None:
        return ranked, "unavailable", None, 0
    head = ranked[: k * RERANK_CANDIDATES]
    try:
        scores = scorer(query, [by_id[cid].content for cid in head])
    except Exception as exc:  # noqa: BLE001 — lỗi model không được làm hỏng truy xuất: giữ thứ tự RRF
        logger.warning("rerank_failed error_type=%s", type(exc).__name__)
        return ranked, "error", None, 0
    limit = settings.relevance_threshold if threshold is None else threshold
    kept = [(cid, s) for cid, s in zip(head, scores, strict=True) if s >= limit]
    kept.sort(key=lambda x: -x[1])
    return [cid for cid, _ in kept], "ok", (max(scores) if scores else None), len(head) - len(kept)
