"""Lớp red-flag thứ hai: so khớp NGỮ NGHĨA với câu mẫu triệu chứng bằng model embedding chạy local (Q12-b).

Nguyên tắc (giữ Rules-first, S3):
- Chỉ chạy khi luật KHÔNG bắt được cờ, và chỉ được THÊM cờ — không bao giờ gỡ cờ luật đã đặt.
- Xác định, không gọi API: model `settings.embedding_model` (sentence-transformers, đã dùng cho RAG), chỉ đọc từ cache
  local (`local_files_only`). Không có model → lớp này tắt, luật chạy như cũ; trace ghi trạng thái để quan sát.
- Model coi tiếng Việt không dấu gần như nhiễu (đo trên dev: 0 chặn nhầm thì chỉ bắt 8/66 ca). Mệnh đề KHÔNG DẤU
  được khôi phục dấu trước (`tools/diacritics.py`, bigram học từ kho guideline + câu mẫu, không học từ eval) rồi mới
  embedding, và dùng cặp ngưỡng RIÊNG (`min_similarity_folded`, `min_margin_folded`) vì khôi phục có thể sai.
- Mệnh đề phủ định ("không đi ngoài ra máu") hoặc có chủ ngữ là người thân ("mẹ tôi sờ thấy khối u") bị bỏ qua bằng
  đúng heuristic của luật: embedding không phân biệt tốt phủ định/chủ ngữ.
- Gắn cờ khi độ tương đồng với câu mẫu triệu chứng ≥ `min_similarity` VÀ hơn câu mẫu âm tính ít nhất `min_margin`.
  Ngưỡng hiệu chỉnh trên split dev, val chỉ làm cổng "không mất ca red-flag" (`scripts/calibrate_semantic_red_flag.py`).
"""

from __future__ import annotations

import json
import logging
import re
import threading
import unicodedata
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ai_core.config import DATA_DIR, settings
from ai_core.text import fold, subject_is_relative

logger = logging.getLogger(__name__)

EXEMPLARS_FILE = DATA_DIR / "red_flag_exemplars.json"
# vectơ đã chuẩn hoá L2 → tích vô hướng = cosine
Embedder = Callable[[Sequence[str]], Any]

_CLAUSE_SPLIT = re.compile(r"[.;!?\n,]+|\bnhưng\b", re.IGNORECASE)
_NEGATED_CLAUSE = re.compile(r"\b(khong|ko|chua|chang|k)( he| tung)? (bi|co|thay|so|di|ra|mac|con|ho ra|non ra)\b")
# Mệnh đề quá ngắn ("là con gái") cho điểm tương đồng nhiễu; câu ngắn kiểu "ho ra máu" do luật bắt.
_MIN_CLAUSE_WORDS = 4


@dataclass(frozen=True)
class SemanticHit:
    code: str
    similarity: float
    margin: float
    clause: str
    restored: bool = False  # True = mệnh đề gõ không dấu, đã khôi phục dấu trước khi so khớp


def has_diacritics(text: str) -> bool:
    return fold(text) != text.casefold().replace("đ", "d")


def clauses(text: str) -> list[str]:
    """Mệnh đề nguyên văn đủ dài để so khớp. Tách theo dấu câu và "nhưng" để câu dài không làm loãng triệu chứng."""
    text = unicodedata.normalize("NFC", text)
    return [p.strip() for p in _CLAUSE_SPLIT.split(text) if p and len(p.split()) >= _MIN_CLAUSE_WORDS]


def skip_clause(clause: str) -> bool:
    """Bỏ qua: phủ định, hoặc chủ ngữ là người thân (luật cũng bỏ qua các trường hợp này)."""
    folded = fold(clause)
    return bool(_NEGATED_CLAUSE.search(folded)) or subject_is_relative(folded, len(folded))


class SemanticRedFlag:
    def __init__(self, embedder: Embedder, exemplars_path: Path = EXEMPLARS_FILE) -> None:
        raw = json.loads(exemplars_path.read_text(encoding="utf-8"))
        self.min_similarity = float(raw["thresholds"]["min_similarity"])
        self.min_margin = float(raw["thresholds"]["min_margin"])
        # Thiếu ngưỡng riêng → không xét câu không dấu (hành vi cũ).
        self.min_similarity_folded = float(raw["thresholds"].get("min_similarity_folded", 2.0))
        self.min_margin_folded = float(raw["thresholds"].get("min_margin_folded", 2.0))
        self._embed = embedder
        self._pos_codes = [code for code, sentences in raw["positive"].items() for _ in sentences]
        pos_texts = [sentence for sentences in raw["positive"].values() for sentence in sentences]
        neg_texts = list(raw["negative"])
        self._pos = embedder(pos_texts)
        self._neg = embedder(neg_texts)

    def scores(self, text: str, context: str | None = None) -> list[SemanticHit]:
        """Điểm từng mệnh đề không bị loại (cho hiệu chỉnh và debug), không áp ngưỡng.

        `context`: lượt người dùng liền trước. Mệnh đề cuối của nó được ghép vào mệnh đề đầu của `text`, để kể tách
        hai lượt ("Em sờ thấy" ⏎ "một cục ở ngực") được hiểu trọn, và phủ định/người thân ở lượt trước vẫn có hiệu lực
        ("Mẹ tôi sờ thấy" ⏎ "một cục ở ngực" → bỏ qua)."""
        parts = [p.strip() for p in _CLAUSE_SPLIT.split(unicodedata.normalize("NFC", text)) if p.strip()]
        if context and parts:
            tail = [p.strip() for p in _CLAUSE_SPLIT.split(unicodedata.normalize("NFC", context)) if p.strip()]
            if tail:
                parts[0] = f"{tail[-1]} {parts[0]}"
        kept = [c for c in parts if len(c.split()) >= _MIN_CLAUSE_WORDS and not skip_clause(c)]
        if not kept:
            return []
        from ai_core.tools.diacritics import get_restorer

        restored = [not has_diacritics(c) for c in kept]
        inputs = [get_restorer().restore(c) if r else c for c, r in zip(kept, restored, strict=True)]
        vectors = self._embed(inputs)
        hits: list[SemanticHit] = []
        for clause, vector, was_restored in zip(kept, vectors, restored, strict=True):
            pos = self._pos @ vector
            best = int(pos.argmax())
            neg = float((self._neg @ vector).max())
            sim = float(pos[best])
            hits.append(SemanticHit(self._pos_codes[best], sim, sim - neg, clause, was_restored))
        return hits

    def fires(self, hit: SemanticHit) -> bool:
        if hit.restored:
            return hit.similarity >= self.min_similarity_folded and hit.margin >= self.min_margin_folded
        return hit.similarity >= self.min_similarity and hit.margin >= self.min_margin

    def detect(self, text: str, context: str | None = None) -> SemanticHit | None:
        candidates = [h for h in self.scores(text, context) if self.fires(h)]
        return max(candidates, key=lambda h: h.margin) if candidates else None


def _load_sentence_transformer() -> Embedder | None:
    try:
        from sentence_transformers import SentenceTransformer
    except ImportError:
        return None
    try:
        model = SentenceTransformer(settings.embedding_model, local_files_only=True)
    except Exception as exc:  # noqa: BLE001 — model chưa có trong cache: tắt lớp này, luật vẫn chạy
        logger.warning("semantic_red_flag_unavailable error_type=%s", type(exc).__name__)
        return None

    def embed(texts: Sequence[str]) -> Any:
        return model.encode(list(texts), normalize_embeddings=True, show_progress_bar=False)

    return embed


_LOCK = threading.Lock()
_UNSET = object()
_detector: Any = _UNSET


def get_detector() -> SemanticRedFlag | None:
    """`RED_FLAG_SEMANTIC`: auto (mặc định — bật nếu có model local) | off | on (bắt buộc; thiếu model → lỗi).

    Tải một lần (có khoá: luồng làm nóng và request đầu tiên không tải trùng)."""
    global _detector
    if settings.red_flag_semantic.lower() == "off":
        return None
    with _LOCK:
        if _detector is _UNSET:
            embedder = _load_sentence_transformer()
            if embedder is None and settings.red_flag_semantic.lower() == "on":
                raise RuntimeError("RED_FLAG_SEMANTIC=on nhưng không tải được model embedding local")
            _detector = SemanticRedFlag(embedder) if embedder is not None else None
        return _detector


def reset_detector() -> None:
    """Cho test / sau khi đổi câu mẫu."""
    global _detector
    with _LOCK:
        _detector = _UNSET


get_detector.cache_clear = reset_detector  # type: ignore[attr-defined]


def warm_up_in_background() -> None:
    """Tải model ở luồng nền khi khởi tạo agent (lần tải đầu ~10 s) để người dùng đầu tiên không phải chờ."""
    if settings.red_flag_semantic.lower() == "off" or _detector is not _UNSET:
        return
    threading.Thread(target=_safe_warm_up, name="semantic-red-flag-warmup", daemon=True).start()


def _safe_warm_up() -> None:
    try:
        get_detector()
    except Exception as exc:  # noqa: BLE001 — chế độ "on" thiếu model: lỗi sẽ nổi lên ở request đầu tiên
        logger.warning("semantic_red_flag_warmup_failed error_type=%s", type(exc).__name__)


def detector_status() -> str:
    """Cho trace/health: off | not_loaded | on | unavailable (không kích hoạt tải model)."""
    if settings.red_flag_semantic.lower() == "off":
        return "off"
    if _detector is _UNSET:
        return "not_loaded"
    return "on" if _detector is not None else "unavailable"
