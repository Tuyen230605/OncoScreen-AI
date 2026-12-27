"""O1 — giá token (USD / 1 triệu token) để tính chi phí mỗi lượt gọi LLM.

Quy tắc: provider `ollama`/`mock` và model có hậu tố `:free` (OpenRouter) = 0. Model khác lấy từ
`data/pricing.json` — CHỈ ghi giá đã kiểm trên trang của provider, kèm ngày kiểm. Model không có giá → `None`
(chi phí "chưa biết"), không tự điền giá đoán.
"""

from __future__ import annotations

import json
from functools import lru_cache

from ai_core.config import DATA_DIR

FREE_PROVIDERS = {"ollama", "mock"}


@lru_cache(maxsize=1)
def _table() -> dict[str, dict]:
    path = DATA_DIR / "pricing.json"
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8")).get("models", {})


def price_per_mtok(provider: str, model: str) -> tuple[float, float] | None:
    """(giá input, giá output) USD / 1M token; None nếu chưa biết."""
    if provider in FREE_PROVIDERS or model.endswith(":free"):
        return 0.0, 0.0
    entry = _table().get(f"{provider}:{model}") or _table().get(model)
    if not entry:
        return None
    return float(entry["input_per_mtok"]), float(entry["output_per_mtok"])


def cost_usd(provider: str, model: str, input_tokens: int, output_tokens: int) -> float | None:
    price = price_per_mtok(provider, model)
    if price is None:
        return None
    return (input_tokens * price[0] + output_tokens * price[1]) / 1_000_000
