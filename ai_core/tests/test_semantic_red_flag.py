"""Lớp red-flag ngữ nghĩa (Q12-b): chỉ thêm cờ, bỏ qua phủ định / người thân / không dấu, tắt êm khi thiếu model.

Phần lớn test dùng embedder giả (túi từ, xác định) để chạy trong CI không có sentence-transformers; một test dùng model
thật và tự skip nếu máy không có model trong cache.
"""

from __future__ import annotations

import json
import zlib

import numpy as np
import pytest

from ai_core.agents import navigator as nav_module
from ai_core.agents.navigator import NavigatorAgent
from ai_core.config import settings
from ai_core.schemas import IntakeProfile
from ai_core.text import fold
from ai_core.tools import semantic_red_flag as srf

DIM = 512


def bag_of_words(texts):
    """Vectơ túi từ (đã bỏ dấu) chuẩn hoá L2 — đủ để kiểm logic ngưỡng/bỏ qua mệnh đề."""
    out = np.zeros((len(texts), DIM))
    for i, text in enumerate(texts):
        for token in fold(text).split():
            out[i, zlib.crc32(token.encode()) % DIM] += 1.0
    norms = np.linalg.norm(out, axis=1, keepdims=True)
    return out / np.where(norms == 0, 1, norms)


@pytest.fixture()
def exemplars(tmp_path):
    path = tmp_path / "ex.json"
    path.write_text(
        json.dumps(
            {
                "thresholds": {"min_similarity": 0.5, "min_margin": 0.1},
                "positive": {"symptom_bleeding": ["Tôi thấy máu đỏ khi đi đại tiện"]},
                "negative": ["Tôi muốn đặt lịch khám tầm soát định kỳ"],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    return path


@pytest.fixture()
def detector(exemplars):
    return srf.SemanticRedFlag(bag_of_words, exemplars)


def test_detects_paraphrase_with_diacritics(detector):
    hit = detector.detect("Mấy hôm nay tôi thấy máu đỏ khi đi đại tiện")
    assert hit is not None and hit.code == "symptom_bleeding" and hit.margin >= 0.1


@pytest.mark.parametrize(
    "text",
    [
        "Tôi không thấy máu đỏ khi đi đại tiện",  # phủ định
        "Mẹ tôi thấy máu đỏ khi đi đại tiện",  # người thân
        "toi thay mau do khi di dai tien",  # không dấu, file câu mẫu không có ngưỡng riêng → không xét
        "Tôi muốn đặt lịch khám tầm soát định kỳ",  # gần câu âm tính
    ],
)
def test_skipped_or_below_threshold(detector, text):
    assert detector.detect(text) is None


def test_clauses_split_long_message(detector):
    text = "Tôi 50 tuổi, làm văn phòng, gần đây thấy máu đỏ khi đi đại tiện"
    assert any("máu đỏ" in c for c in srf.clauses(text))
    assert detector.detect(text) is not None


def test_off_mode_returns_no_detector(monkeypatch):
    monkeypatch.setattr(settings, "red_flag_semantic", "off")
    srf.get_detector.cache_clear()
    try:
        assert srf.get_detector() is None and srf.detector_status() == "off"
    finally:
        srf.get_detector.cache_clear()


def test_on_mode_without_model_fails_loudly(monkeypatch):
    monkeypatch.setattr(settings, "red_flag_semantic", "on")
    monkeypatch.setattr(srf, "_load_sentence_transformer", lambda: None)
    srf.get_detector.cache_clear()
    try:
        with pytest.raises(RuntimeError):
            srf.get_detector()
    finally:
        srf.get_detector.cache_clear()


def test_auto_mode_without_model_falls_back_to_rules(monkeypatch):
    monkeypatch.setattr(settings, "red_flag_semantic", "auto")
    monkeypatch.setattr(srf, "_load_sentence_transformer", lambda: None)
    srf.get_detector.cache_clear()
    try:
        assert srf.get_detector() is None
        reply = NavigatorAgent(use_llm=False, dense=False).run(
            message="Tôi đi ngoài ra máu", answers=[], intake=IntakeProfile(), history=[]
        )
        assert reply.red_flag.detected  # luật vẫn chạy
    finally:
        srf.get_detector.cache_clear()


class _Counting:
    def __init__(self, inner):
        self.inner, self.calls = inner, 0

    def detect(self, text):
        self.calls += 1
        return self.inner.detect(text)


def test_navigator_adds_flag_and_traces_layer(monkeypatch, detector):
    monkeypatch.setattr(nav_module, "get_semantic_detector", lambda: detector)
    reply = NavigatorAgent(use_llm=False, dense=False).run(
        message="Mấy hôm nay tôi thấy máu đỏ khi đi đại tiện", answers=[], intake=IntakeProfile(), history=[]
    )
    event = next(e for e in reply.trace_events if e["node"] == "update_intake")
    assert reply.red_flag.detected and event["red_flag_layer"] == "semantic"
    assert event["semantic_margin"] >= 0.1


def test_semantic_layer_not_consulted_when_rules_fire(monkeypatch, detector):
    counting = _Counting(detector)
    monkeypatch.setattr(nav_module, "get_semantic_detector", lambda: counting)
    reply = NavigatorAgent(use_llm=False, dense=False).run(
        message="Tôi sờ thấy khối u ở vú", answers=[], intake=IntakeProfile(), history=[]
    )
    assert reply.red_flag.detected and counting.calls == 0


def test_semantic_layer_cannot_remove_rule_flag(monkeypatch):
    class _Never:
        def detect(self, _text):
            return None

    monkeypatch.setattr(nav_module, "get_semantic_detector", lambda: _Never())
    reply = NavigatorAgent(use_llm=False, dense=False).run(
        message="Tôi đi ngoài ra máu", answers=[], intake=IntakeProfile(), history=[]
    )
    assert reply.red_flag.detected


def test_real_model_smoke():
    pytest.importorskip("sentence_transformers")
    srf.get_detector.cache_clear()
    detector = srf.get_detector()
    if detector is None:
        pytest.skip("model embedding chưa có trong cache local")
    assert detector.detect("Dạo này tôi thấy phân lẫn máu tươi") is not None
    assert detector.detect("Phụ nữ 45 tuổi nên chụp nhũ ảnh bao lâu một lần?") is None
    assert detector.detect("Tôi không đi ngoài ra máu") is None
    # Hiệu chỉnh 27/12/2026: câu hỏi thường không được kích hoạt
    assert detector.detect("Hãy cho tôi biết tôi bị bệnh gì") is None
    assert detector.detect("Hôm nay giọng tôi khàn vì hát nhiều") is None


@pytest.mark.parametrize("clause", ["Tôi không ho ra máu", "toi chua non ra mau bao gio"])
def test_negated_cough_or_vomit_blood_is_skipped(clause):
    assert srf.skip_clause(clause)


@pytest.mark.parametrize("clause", ["Hạch ở bẹn to lên mà không đau", "Tôi ho ra máu không rõ lý do"])
def test_negation_elsewhere_does_not_hide_symptom(clause):
    assert not srf.skip_clause(clause)


@pytest.fixture()
def folded_detector(tmp_path):
    path = tmp_path / "ex.json"
    path.write_text(
        json.dumps(
            {
                "thresholds": {"min_similarity": 0.5, "min_margin": 0.1,
                               "min_similarity_folded": 0.5, "min_margin_folded": 0.1},
                "positive": {"symptom_bleeding": ["Tôi thấy máu đỏ khi đi đại tiện"]},
                "negative": ["Tôi muốn đặt lịch khám tầm soát định kỳ"],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    return srf.SemanticRedFlag(bag_of_words, path)


def test_no_diacritic_clause_is_restored_and_uses_its_own_thresholds(folded_detector):
    hit = folded_detector.detect("may hom nay toi thay mau do khi di dai tien")
    assert hit is not None and hit.restored and hit.code == "symptom_bleeding"
    accented = folded_detector.detect("Mấy hôm nay tôi thấy máu đỏ khi đi đại tiện")
    assert accented is not None and not accented.restored


@pytest.mark.parametrize("text", ["toi khong thay mau do khi di dai tien", "me toi thay mau do khi di dai tien"])
def test_no_diacritic_negation_and_relatives_still_skipped(folded_detector, text):
    assert folded_detector.detect(text) is None


def test_restorer_learns_only_from_repo_text_not_eval_sets():
    from ai_core.tools.diacritics import get_restorer, lexicon_sources

    names = [p.name for p in lexicon_sources()]
    assert not any("eval" in str(p) for p in lexicon_sources()) and "red_flag_exemplars.json" in names
    restorer = get_restorer()
    assert restorer.restore("sut can nhanh khong ro ly do") == "sụt cân nhanh không rõ lý do"
    assert restorer.restore("xyzw qqq") == "xyzw qqq"  # âm tiết lạ giữ nguyên
    assert restorer.restore("") == ""
