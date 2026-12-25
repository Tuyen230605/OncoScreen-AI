"""Chat model giả cho fault-injection (R1): mô phỏng provider lỗi/chậm/trả sai schema mà không cần mạng."""

from __future__ import annotations

import time
from typing import Any

SECRET = "SECRET-provider-detail-7f3a"  # nếu chuỗi này lọt ra câu trả lời → rò chi tiết lỗi nội bộ


class FakeChatModel:
    """`with_structured_output(schema).invoke(messages)` như langchain.

    `behaviour`: exception (ném ra), dict (trả về), hoặc callable(schema_name) → exception | dict.
    `delay`: số giây ngủ trước khi xử lý (mô phỏng provider treo).
    """

    def __init__(self, behaviour: Any, *, delay: float = 0.0) -> None:
        self.behaviour = behaviour
        self.delay = delay
        self.calls: list[str] = []

    def with_structured_output(self, schema: type) -> _Bound:
        return _Bound(self, schema.__name__)


class _Bound:
    def __init__(self, model: FakeChatModel, schema_name: str) -> None:
        self.model = model
        self.schema_name = schema_name

    def invoke(self, _messages: Any) -> Any:
        self.model.calls.append(self.schema_name)
        if self.model.delay:
            time.sleep(self.model.delay)
        out = self.model.behaviour
        if callable(out) and not isinstance(out, BaseException):
            out = out(self.schema_name)
        if isinstance(out, BaseException):
            raise out
        return out
