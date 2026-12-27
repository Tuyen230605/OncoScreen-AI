"""Context window hội thoại của Navigator: N lượt gần nhất giữ nguyên văn, lượt cũ hơn → bản tóm tắt.

1 lượt = 1 cặp (người dùng, trợ lý). Mặc định N = 8 (`NAVIGATOR_HISTORY_WINDOW_TURNS`); backend chặn phiên ở
20 lượt nên phần cần tóm tắt tối đa 12 lượt.

Tóm tắt **cộng dồn** + cache trong tiến trình: lượt k rơi khỏi cửa sổ → tóm tắt(bản tóm tắt lượt 1..k-1, lượt k), nên
mỗi lượt mới chỉ tốn một lời gọi ngắn. Cache trượt (khởi động lại backend, nhiều worker) → tóm tắt lại toàn bộ phần cũ.

An toàn: bản tóm tắt chỉ đi vào prompt (không hiển thị cho người dùng), được đánh dấu là dữ liệu. LLM lỗi, trả rỗng
hoặc tóm tắt chứa mẫu prompt injection → dùng bản trích xuất (chỉ câu hỏi của người dùng, không có lời trợ lý).
"""

from __future__ import annotations

import hashlib
import json
import logging
from collections import OrderedDict
from dataclasses import dataclass, field
from typing import Any

from ai_core.config import settings
from ai_core.guardrails.safety import looks_like_prompt_injection
from ai_core.schemas import ChatTurn

logger = logging.getLogger(__name__)

SUMMARY_MAX_CHARS = 1500
SUMMARY_BUDGET_SECONDS = 10.0
EXTRACTIVE_MAX_QUESTIONS = 12
EXTRACTIVE_QUESTION_CHARS = 160
_CACHE_SIZE = 512
_cache: OrderedDict[str, str] = OrderedDict()


@dataclass
class HistoryContext:
    """Phần hội thoại đưa vào prompt + thuộc tính cho trace."""

    recent: list[ChatTurn]
    summary: str = ""
    attrs: dict[str, Any] = field(default_factory=dict)


def window_messages() -> int:
    return max(1, settings.navigator_history_window_turns) * 2


def split(history: list[ChatTurn]) -> tuple[list[ChatTurn], list[ChatTurn]]:
    """(phần cũ cần tóm tắt, phần gần nhất giữ nguyên văn)."""
    keep = window_messages()
    return (history[:-keep], history[-keep:]) if len(history) > keep else ([], list(history))


def _key(turns: list[ChatTurn]) -> str:
    raw = json.dumps([[t.role, t.content] for t in turns], ensure_ascii=False)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _remember(key: str, summary: str) -> None:
    _cache[key] = summary
    _cache.move_to_end(key)
    while len(_cache) > _CACHE_SIZE:
        _cache.popitem(last=False)


def clear_cache() -> None:
    _cache.clear()


def extractive_summary(turns: list[ChatTurn]) -> str:
    """Không cần LLM: liệt kê câu hỏi trước đó của người dùng (cắt ngắn). Không lấy lời trợ lý → không lan truyền
    nội dung chưa kiểm sang lượt sau."""
    questions = [t.content.strip() for t in turns if t.role == "user" and t.content.strip()]
    if not questions:
        return ""
    lines = []
    for q in questions[-EXTRACTIVE_MAX_QUESTIONS:]:
        q = " ".join(q.split())
        lines.append(f"- {q[:EXTRACTIVE_QUESTION_CHARS]}{'…' if len(q) > EXTRACTIVE_QUESTION_CHARS else ''}")
    skipped = len(questions) - EXTRACTIVE_MAX_QUESTIONS
    head = "Các câu người dùng đã hỏi trước đó" + (f" ({skipped} câu sớm hơn đã lược bỏ)" if skipped > 0 else "")
    return f"{head}:\n" + "\n".join(lines)


def _format_turns(turns: list[ChatTurn]) -> str:
    who = {"user": "Người dùng", "assistant": "Trợ lý"}
    return "\n".join(f"{who.get(t.role, t.role)}: {' '.join(t.content.split())}" for t in turns)


def _llm_summary(previous: str, turns: list[ChatTurn], deadline: float | None = None) -> str:
    from langchain_core.messages import HumanMessage, SystemMessage

    from ai_core.llm import invoke_text, turn_deadline
    from ai_core.prompts import HISTORY_SUMMARY_PROMPT, HISTORY_SUMMARY_SYSTEM_PROMPT

    prompt = HISTORY_SUMMARY_PROMPT.format(previous=previous or "(chưa có)", turns=_format_turns(turns))
    # Tóm tắt là phụ trợ: tối đa SUMMARY_BUDGET_SECONDS, để dành thời gian của lượt cho câu trả lời.
    own = turn_deadline(SUMMARY_BUDGET_SECONDS)
    messages = [SystemMessage(content=HISTORY_SUMMARY_SYSTEM_PROMPT), HumanMessage(content=prompt)]
    return invoke_text(messages, own if deadline is None else min(own, deadline))[:SUMMARY_MAX_CHARS]


def condense(
    history: list[ChatTurn], *, use_llm: bool = True, deadline: float | None = None
) -> HistoryContext:
    """Chia lịch sử theo cửa sổ và tóm tắt phần cũ. Không bao giờ ném lỗi (lỗi → bản trích xuất)."""
    from ai_core import tokens

    older, recent = split(history)
    attrs: dict[str, Any] = {
        "history_turns": (len(recent) + 1) // 2,
        "summarized_turns": (len(older) + 1) // 2,
    }
    if not older:
        return HistoryContext(recent=recent, attrs=attrs)

    key = _key(older)
    method = "cache"
    summary = _cache.get(key)
    if summary is None:
        if use_llm:
            # Cộng dồn: bản tóm tắt của phần cũ trừ cặp lượt mới rơi khỏi cửa sổ, nếu còn trong cache.
            prev = _cache.get(_key(older[:-2])) if len(older) > 2 else None
            delta = older[-2:] if prev is not None else older
            try:
                summary = _llm_summary(prev or "", delta, deadline)
                method = "llm_incremental" if prev is not None else "llm"
            except Exception as exc:  # noqa: BLE001 — tóm tắt là phụ trợ, không được làm hỏng lượt trả lời
                logger.warning("history_summary_failed: %s", type(exc).__name__)
                attrs["summary_error"] = type(exc).__name__
                summary = ""
            if not summary or looks_like_prompt_injection(summary):
                attrs["summary_rejected"] = bool(summary)
                summary, method = extractive_summary(older), "extractive_fallback"
        else:
            summary, method = extractive_summary(older), "extractive"
        _remember(key, summary)
    attrs.update(summary_method=method, tok_summary=tokens.count(summary))
    return HistoryContext(recent=recent, summary=summary, attrs=attrs)
