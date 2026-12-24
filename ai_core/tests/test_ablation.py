"""E5 — ablation: cô lập khỏi sản phẩm, cổng môi trường/split, chạy được bằng model giả, McNemar."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from ai_core import ablation as ab
from ai_core.config import AI_CORE_DIR
from ai_core.eval_splits import resolve_cases
from ai_core.mock import MockAgent
from ai_core.real_eval import load_rows

REPO = AI_CORE_DIR.parent
_IMPORTS_ABLATION = re.compile(
    r"^\s*(from ai_core import .*\bablation\b|from ai_core\.ablation import|import ai_core\.ablation)", re.M
)


def test_product_code_never_imports_ablation():
    assert _IMPORTS_ABLATION.search("    from ai_core import ablation as ab")  # regex bắt đúng kiểu import
    product = [*(AI_CORE_DIR / "ai_core").rglob("*.py"), *(REPO / "backend" / "app").rglob("*.py")]
    offenders = [
        str(p.relative_to(REPO))
        for p in product
        if p.name not in ("ablation.py", "cli.py") and _IMPORTS_ABLATION.search(p.read_text(encoding="utf-8"))
    ]
    assert offenders == []


@pytest.mark.parametrize(("env", "split"), [(None, "val"), ("1", "dev"), ("1", "all")])
def test_gate_refuses_without_env_or_on_tuning_splits(monkeypatch, env, split):
    if env is None:
        monkeypatch.delenv(ab.ENV_FLAG, raising=False)
    else:
        monkeypatch.setenv(ab.ENV_FLAG, env)
    with pytest.raises(ab.AblationDisabled):
        ab.ensure_enabled(split)


class _Model:
    """Model giả: luôn báo khẩn cấp=False, gợi ý 'breast', trả lời có một con số không có căn cứ."""

    def with_structured_output(self, schema, include_raw=False):  # noqa: ANN001
        class _B:
            def invoke(self, _messages):  # noqa: ANN001
                parsed = schema(urgent_referral=False, cancer_types=["breast"],
                                reply="Phụ nữ nên chụp nhũ ảnh mỗi 7 năm để tầm soát ung thư vú.")
                return {"raw": None, "parsed": parsed, "parsing_error": None}

        return _B()


def test_runs_all_configs_with_fake_model(monkeypatch, tmp_path):
    from ai_core import llm

    monkeypatch.setenv(ab.ENV_FLAG, "1")
    monkeypatch.setattr(llm, "get_chat_model", lambda: _Model())
    cases = sorted(resolve_cases("navigator", None, "val"), key=lambda c: c["id"])[:6]
    new = ab.run_ablation(["A0", "A1", "A4", "A5"], cases, "val", "fake:free", budget_calls=1000,
                          agent_factory=MockAgent, results_dir=tmp_path)
    assert new == {"A0": 6, "A1": 6, "A4": 6, "A5": 6}
    rows = {c: load_rows(ab.result_path(c, "val", "fake:free", tmp_path)) for c in ("A0", "A1", "A4", "A5")}
    a0 = ab.summarize(rows["A0"])
    assert a0["answers_with_ungrounded_numbers"] == 1.0  # "mỗi 7 năm" không có bằng chứng nào
    if any(r["red_flag_expected"] for r in rows["A0"]):
        assert a0["red_flag_recall"] == 0.0  # LLM giả không bao giờ báo khẩn cấp; A5 (MockAgent) bắt được
        assert ab.summarize(rows["A5"])["red_flag_recall"] == 1.0
    assert all(r["note"] == ab.NOT_FOR_USERS for r in rows["A0"])
    assert all(Path(ab.result_path("A0", "val", "fake:free", tmp_path)).is_relative_to(tmp_path) for _ in [0])
    # Chạy lại: checkpoint, không gọi thêm
    assert ab.run_ablation(["A0"], cases, "val", "fake:free", results_dir=tmp_path) == {"A0": 0}


def test_budget_stops_before_overspending(monkeypatch, tmp_path):
    from ai_core import llm

    monkeypatch.setenv(ab.ENV_FLAG, "1")
    monkeypatch.setattr(llm, "get_chat_model", lambda: _Model())
    cases = resolve_cases("navigator", None, "val")[:6]
    new = ab.run_ablation(["A0", "A1"], cases, "val", "fake:free", budget_calls=4, results_dir=tmp_path)
    assert sum(new.values()) == 4


def test_case_text_renders_questionnaire():
    text = ab.case_text({"answers": [{"question_id": "age", "value": 55}, {"question_id": "smoking", "value": True}]})
    assert "age: 55" in text and "smoking: có" in text


def test_mcnemar():
    assert ab.mcnemar([True] * 5, [True] * 5) == (0, 0, None)
    b01, b10, p = ab.mcnemar([False] * 8 + [True] * 2, [True] * 10)
    assert (b01, b10) == (8, 0) and p == pytest.approx(0.0078, abs=1e-4)


def test_cli_accepts_paid_openrouter_model(monkeypatch, capsys):
    """C-5: model trả phí không còn bị chặn (chỉ in nhắc chi phí); cổng ONCOSCREEN_ABLATION vẫn giữ nguyên."""
    import argparse

    from ai_core import cli

    monkeypatch.delenv(ab.ENV_FLAG, raising=False)
    args = argparse.Namespace(provider="openrouter", model="google/gemma-4-31b-it", allow_paid=False, split="val",
                              i_understand_heldout=False, configs="A0", budget=45, summary_only=False)
    assert cli.ablation_cmd(args) == 2  # dừng ở cổng môi trường, không phải ở chốt :free
    out = capsys.readouterr().out
    assert "không phải model :free" in out and "Từ chối" not in out and ab.ENV_FLAG in out
