"""Thang mức độ chắc chắn trong dữ liệu đã lưu: đọc được cả phiên cũ (thang 0–5) lẫn phiên mới (thang 1–3).

Hai thang trùng số nhưng khác nghĩa (mức 3 cũ KHÔNG có guardrail, mức 3 mới đầy đủ guardrail) nên mỗi bản ghi mới mang
dấu `certainty_scale`; bản ghi không có dấu là thang cũ và được quy đổi khi đọc, không sửa dữ liệu trong DB.
"""

from __future__ import annotations

from ai_core.certainty import MAX_LEVEL

SCALE_KEY = "certainty_scale"
# 0 LLM thuần → 1; 1 BM25, 2 dense, 3 lai, 4 +luật (đều không guardrail) → 2 là mức gần nhất; 5 đầy đủ → 3
_LEGACY = {0: 1, 1: 2, 2: 2, 3: 2, 4: 2, 5: 3}


def stamp(data: dict) -> dict:
    """Đánh dấu bản ghi (tin nhắn, last_reply) dùng thang hiện tại, trước khi lưu."""
    return {**data, SCALE_KEY: MAX_LEVEL}


def read(data: dict) -> dict:
    """Bản ghi đã lưu → theo thang hiện tại, bỏ dấu (NavigatorReply không nhận trường lạ)."""
    out = {k: v for k, v in data.items() if k != SCALE_KEY}
    level = out.get("certainty_level")
    if data.get(SCALE_KEY) != MAX_LEVEL and level is not None:
        out["certainty_level"] = _LEGACY[level]
    return out
