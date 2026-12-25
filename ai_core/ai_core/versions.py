"""Phiên bản của những thứ quyết định hành vi agent: prompt, bộ luật tầm soát, kho tri thức, model.

Gắn vào mọi trace (event đầu tiên + metadata Langfuse) để khi so hai trace có thể biết khác biệt đến từ đâu:
đổi prompt, đổi luật, nạp thêm tài liệu hay đổi model. Hash nội dung (12 ký tự sha256) — đổi một chữ là đổi version.
"""

from __future__ import annotations

import hashlib
import json
from functools import lru_cache

from ai_core import prompts
from ai_core.config import DATA_DIR


def _short_hash(parts: list[str]) -> str:
    digest = hashlib.sha256()
    for part in parts:
        digest.update(part.encode("utf-8"))
        digest.update(b"\0")
    return digest.hexdigest()[:12]


@lru_cache(maxsize=1)
def prompt_version() -> str:
    names = sorted(n for n in dir(prompts) if n.isupper() and isinstance(getattr(prompts, n), str))
    return _short_hash([f"{n}={getattr(prompts, n)}" for n in names])


@lru_cache(maxsize=1)
def rules_version() -> str:
    """`<version khai báo>+<hash nội dung>`: phát hiện cả trường hợp sửa luật mà quên tăng version.
    Hash gồm luật tầm soát + luật red-flag (cả hai quyết định đầu ra rules-first)."""
    raw = (DATA_DIR / "screening_rules.json").read_text(encoding="utf-8")
    red_flags = (DATA_DIR / "red_flags.json").read_text(encoding="utf-8")
    return f"{json.loads(raw).get('version', '?')}+{_short_hash([raw, red_flags])}"


@lru_cache(maxsize=1)
def kb_version() -> str:
    files = sorted((DATA_DIR / "guidelines").glob("*.md"))
    return _short_hash([f"{f.name}:{f.read_text(encoding='utf-8')}" for f in files])


def versions() -> dict[str, str]:
    return {"prompt_version": prompt_version(), "rules_version": rules_version(), "kb_version": kb_version()}


def reset_cache() -> None:
    for fn in (prompt_version, rules_version, kb_version):
        fn.cache_clear()
