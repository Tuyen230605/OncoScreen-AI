from ai_core.rag.corpus import load_docs
from ai_core.schemas import CancerType, Gender, IntakeProfile, RiskLevel
from ai_core.tools.eligibility import evaluate, load_rules


def _types(intake: IntakeProfile) -> list[str]:
    return sorted(s.cancer_type.value for s in evaluate(intake).suggestions)


def test_every_rule_points_to_existing_guideline_section():
    docs = load_docs()
    for rule in load_rules():
        assert rule.doc_id in docs and rule.section in docs[rule.doc_id].sections


def test_female_45():
    assert _types(IntakeProfile(age=45, gender=Gender.female)) == ["breast", "cervical", "colorectal"]


def test_male_smoker_needs_20_pack_years_for_lung():
    heavy = IntakeProfile(age=55, gender=Gender.male, smoking=True, pack_years=30)
    light = IntakeProfile(age=55, gender=Gender.male, smoking=True, pack_years=5)
    assert _types(heavy) == ["colorectal", "lung", "prostate"]
    assert _types(light) == ["colorectal", "prostate"]
    assert any(f.cancer_type == CancerType.lung and f.level == RiskLevel.high for f in evaluate(heavy).risk_factors)


def test_family_history_marks_elevated_risk_with_note():
    result = evaluate(IntakeProfile(age=45, gender=Gender.female, family_history=[CancerType.breast]))
    breast = next(s for s in result.suggestions if s.cancer_type == CancerType.breast)
    assert breast.elevated_risk and breast.note
    assert all(s.sources for s in result.suggestions)


def test_hepatitis_triggers_liver_surveillance():
    assert "liver" in _types(IntakeProfile(age=40, gender=Gender.male, hepatitis_b_or_c=True))


def _liver(intake: IntakeProfile):
    result = evaluate(intake)
    return [s for s in result.suggestions if s.cancer_type == CancerType.liver], result


def test_liver_surveillance_follows_moh_3129():
    """Bộ Y tế QĐ 3129/QĐ-BYT: viêm gan B/C mạn hoặc xơ gan không do virus → 6 tháng; xơ gan do virus → 3 tháng."""
    liver, hepatitis = _liver(IntakeProfile(age=30, gender=Gender.male, hepatitis_b_or_c=True))
    assert len(liver) == 1 and liver[0].interval_months == 6 and liver[0].elevated_risk
    assert liver[0].sources[0].doc_id == "liver_moh_2020"
    assert any(f.cancer_type == CancerType.liver and f.level == RiskLevel.high for f in hepatitis.risk_factors)
    liver, _ = _liver(IntakeProfile(age=30, gender=Gender.male, hepatitis_b_or_c=True, cirrhosis=True))
    assert len(liver) == 1 and liver[0].interval_months == 3
    liver, _ = _liver(IntakeProfile(age=50, gender=Gender.male, cirrhosis=True))  # xơ gan không do virus
    assert len(liver) == 1 and liver[0].interval_months == 6


def _breast(**kw):
    suggestions = evaluate(IntakeProfile(gender=Gender.female, **kw)).suggestions
    return [s for s in suggestions if s.cancer_type == CancerType.breast]


def test_breast_schedule_follows_moh_3898():
    """Bộ Y tế QĐ 3898/QĐ-BYT: 25–39 khám lâm sàng 1–3 năm; 40–70 khám + X-quang vú hằng năm; trên 70 trao đổi."""
    young = _breast(age=30)
    assert len(young) == 1 and young[0].interval_months is None and "1-3 năm" in young[0].method
    mid = _breast(age=45)
    assert len(mid) == 1 and mid[0].interval_months == 12 and "X-quang" in mid[0].method
    assert mid[0].sources[0].doc_id == "breast_moh_2025"
    old = _breast(age=75)
    assert len(old) == 1 and old[0].interval_months is None
    assert _breast(age=20) == []


def test_first_degree_family_history_uses_moh_high_risk_schedule_from_25():
    high = _breast(age=28, family_history=[CancerType.breast])
    assert len(high) == 1 and high[0].rule_id == "breast_moh_high_risk_family"
    assert high[0].interval_months == 12 and high[0].elevated_risk and high[0].note
    assert len(_breast(age=45, family_history=[CancerType.breast])) == 1  # không kèm luật nguy cơ trung bình


def test_former_smoker_quit_over_15_years_is_not_eligible_for_lung():
    # `smoking` = "đang hút hoặc bỏ dưới 15 năm" (cùng nghĩa câu hỏi bảng hỏi); intake đặt False khi bỏ > 15 năm.
    assert "lung" not in _types(IntakeProfile(age=65, gender=Gender.male, smoking=False, pack_years=30))


def test_unknown_demographics_or_personal_history_give_no_suggestions():
    assert not evaluate(IntakeProfile(age=45)).evaluated
    assert evaluate(IntakeProfile(age=45, gender=Gender.female, personal_cancer_history=True)).suggestions == []


def test_rule_source_follows_corpus_after_reload(tmp_path, monkeypatch):
    """Trước đây `load_rules()` giữ đoạn trích của lần nạp kho đầu tiên → sau ingest API vẫn trích guideline cũ."""
    import shutil

    from ai_core.config import DATA_DIR
    from ai_core.rag import corpus
    from ai_core.tools.eligibility import load_rules

    rule = next(r for r in load_rules() if r.doc_id == "colorectal_uspstf_2021")
    assert "DÒNG MỚI" not in rule.source.excerpt
    shutil.copytree(DATA_DIR / "guidelines", tmp_path / "guidelines")
    path = tmp_path / "guidelines" / "colorectal_uspstf_2021.md"
    text = path.read_text(encoding="utf-8").replace("## Khuyến nghị\n", "## Khuyến nghị\nDÒNG MỚI.\n")
    path.write_text(text, encoding="utf-8")
    monkeypatch.setattr(corpus, "DATA_DIR", tmp_path)
    corpus.load_docs.cache_clear()  # như ingest
    try:
        assert "DÒNG MỚI" in rule.source.excerpt  # cùng đối tượng luật đã cache, không cần nạp lại luật
    finally:
        monkeypatch.undo()
        corpus.load_docs.cache_clear()
