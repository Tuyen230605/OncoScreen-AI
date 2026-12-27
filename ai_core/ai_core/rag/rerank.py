"""Q7 — xếp hạng lại bằng cross-encoder local và ngưỡng liên quan.

- Cross-encoder đa ngữ (`RERANKER_MODEL`, mặc định mMiniLMv2 huấn luyện trên mMARCO) chấm từng cặp (câu hỏi, đoạn).
  Chạy local, không gửi dữ liệu ra ngoài; chỉ đọc từ cache (`local_files_only`). Tải model một lần bằng
  `python -m ai_core.cli rerank-download`.
- `RERANK`: off (mặc định — xem số đo ở config.py) | auto (bật nếu có model trong cache) | on (bắt buộc; thiếu
  model → lỗi).
  Không có model (CI) → retriever giữ hành vi cũ (RRF), không áp ngưỡng; trace ghi `rerank=unavailable`.
- Ngưỡng (`RELEVANCE_THRESHOLD`) áp lên điểm cross-encoder của ứng viên: thấp hơn ngưỡng thì bỏ. Mọi ứng viên dưới
  ngưỡng → không có nguồn → agent trả lời "chưa đủ căn cứ" thay vì trích đoạn không liên quan. Ngưỡng chọn trên dev
  (`scripts/calibrate_relevance.py`), báo cáo trên val.
"""

from __future__ import annotations

import logging
import threading
from collections.abc import Callable, Sequence
from typing import Any

from ai_core.config import settings

logger = logging.getLogger(__name__)

Scorer = Callable[[str, Sequence[str]], list[float]]

_LOCK = threading.Lock()
_UNSET = object()
_scorer: Any = _UNSET


def _load_cross_encoder() -> Scorer | None:
    try:
        from sentence_transformers import CrossEncoder
    except ImportError:
        return None
    try:
        model = CrossEncoder(settings.reranker_model, max_length=512, local_files_only=True)
    except Exception as exc:  # noqa: BLE001 — model chưa có trong cache: tắt rerank, giữ RRF
        logger.warning("reranker_unavailable error_type=%s", type(exc).__name__)
        return None

    def score(query: str, passages: Sequence[str]) -> list[float]:
        if not passages:
            return []
        out = model.predict([(query, p) for p in passages], show_progress_bar=False)
        return [float(x) for x in out]

    return score


def get_scorer() -> Scorer | None:
    global _scorer
    mode = settings.rerank.lower()
    if mode == "off":
        return None
    with _LOCK:
        if _scorer is _UNSET:
            _scorer = _load_cross_encoder()
        if _scorer is None and mode == "on":
            raise RuntimeError(f"RERANK=on nhưng không nạp được model {settings.reranker_model}")
        return _scorer


def set_scorer(scorer: Scorer | None) -> None:
    """Cho test/eval: thay scorer (None = tắt). `reset()` để nạp lại theo cấu hình."""
    global _scorer
    with _LOCK:
        _scorer = scorer


def reset() -> None:
    set_scorer(_UNSET)  # type: ignore[arg-type]


def download() -> str:
    """Tải model vào cache HF (cần mạng, một lần)."""
    from sentence_transformers import CrossEncoder

    CrossEncoder(settings.reranker_model, max_length=512)
    reset()
    return settings.reranker_model
