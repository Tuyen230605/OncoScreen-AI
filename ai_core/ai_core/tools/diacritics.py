"""Khôi phục dấu tiếng Việt cho câu gõ không dấu — chỉ để lớp red-flag ngữ nghĩa (Q12-b) hiểu được câu.

Model embedding local gần như không hiểu tiếng Việt không dấu. Trước khi embedding, mỗi mệnh đề không dấu được đoán lại
dấu bằng mô hình bigram âm tiết + Viterbi, học từ văn bản có sẵn trong repo:
- kho guideline (`data/guidelines/*.md`), câu mẫu red-flag (`red_flag_exemplars.json`), định nghĩa red-flag
  (`red_flags.json`).
KHÔNG học từ bộ eval nào (tránh rò rỉ sang val/held-out). Âm tiết không có trong từ vựng được giữ nguyên.

Kết quả chỉ dùng nội bộ cho so khớp ngữ nghĩa, không hiển thị cho người dùng và không thay văn bản mà luật đọc
(luật đã so khớp trên dạng bỏ dấu).
"""

from __future__ import annotations

import math
import re
from collections import Counter, defaultdict
from collections.abc import Iterable
from functools import lru_cache
from pathlib import Path

from ai_core.config import DATA_DIR
from ai_core.text import fold

_WORD = re.compile(r"[^\W\d_]+", re.UNICODE)
_SENTENCE = re.compile(r"[.\n;:!?]")
MAX_CANDIDATES = 6
BIGRAM_WEIGHT = 5.0
UNIGRAM_WEIGHT = 0.1
SMOOTHING = 0.1


def lexicon_sources(data_dir: Path = DATA_DIR) -> list[Path]:
    return [
        *sorted((data_dir / "guidelines").glob("*.md")),
        data_dir / "red_flag_exemplars.json",
        data_dir / "red_flags.json",
    ]


class DiacriticRestorer:
    def __init__(self, texts: Iterable[str]) -> None:
        self.unigrams: Counter[str] = Counter()
        self.bigrams: Counter[tuple[str, str]] = Counter()
        candidates: defaultdict[str, Counter[str]] = defaultdict(Counter)
        for text in texts:
            for sentence in _SENTENCE.split(text):
                words = [w.lower() for w in _WORD.findall(sentence)]
                for w in words:
                    self.unigrams[w] += 1
                    candidates[fold(w)][w] += 1
                self.bigrams.update(zip(words, words[1:], strict=False))
        self.candidates = {k: [w for w, _ in v.most_common(MAX_CANDIDATES)] for k, v in candidates.items()}

    def _options(self, token: str) -> list[str]:
        return self.candidates.get(fold(token), [token])

    def _transition(self, prev: str, word: str) -> float:
        score = self.bigrams.get((prev, word), 0) * BIGRAM_WEIGHT + self.unigrams.get(word, 0) * UNIGRAM_WEIGHT
        return math.log(score + SMOOTHING)

    def restore(self, text: str) -> str:
        """Chuỗi âm tiết đã đoán dấu (chữ thường, cách nhau một dấu cách). Câu rỗng → chuỗi rỗng."""
        tokens = _WORD.findall(text.lower())
        if not tokens:
            return ""
        best: dict[str, tuple[float, list[str]]] = {
            w: (math.log(self.unigrams.get(w, 0) + 1), [w]) for w in self._options(tokens[0])
        }
        for token in tokens[1:]:
            step: dict[str, tuple[float, list[str]]] = {}
            for word in self._options(token):
                step[word] = max(
                    ((score + self._transition(prev, word), path) for prev, (score, path) in best.items()),
                    key=lambda x: x[0],
                )
                step[word] = (step[word][0], [*step[word][1], word])
            best = step
        return " ".join(max(best.values(), key=lambda x: x[0])[1])


@lru_cache(maxsize=1)
def get_restorer() -> DiacriticRestorer:
    return DiacriticRestorer(p.read_text(encoding="utf-8") for p in lexicon_sources() if p.exists())
