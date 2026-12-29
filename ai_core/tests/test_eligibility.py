from ai_core.rag.corpus import load_docs
from ai_core.schemas import CancerType, Gender, IntakeProfile, NextAction, RedFlagResult, RiskLevel
from ai_core.tools.eligibility import evaluate, load_rules
from ai_core.tools.triage import service_for, triage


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


# ------------------------------------------------------------- V1: đặc tả v0.5 (USPSTF, chưa bác sĩ duyệt)
def _lung(**kw) -> bool:
    intake = IntakeProfile(age=60, gender=Gender.male, pack_years=30, **kw)
    return "lung" in _types(intake)


def test_former_smoker_quit_under_15_years_is_eligible():
    assert _lung(smoking=False, years_since_quit=5)
    assert _lung(smoking=True, years_since_quit=14.5)


def test_quit_15_years_or_more_is_not_eligible():
    assert not _lung(smoking=False, years_since_quit=15)
    assert not _lung(smoking=True, years_since_quit=20)  # số năm đã bỏ ưu tiên hơn cờ smoking


def test_unknown_quit_time_asks_instead_of_excluding():
    from ai_core.tools.intake import missing_info

    intake = IntakeProfile(age=60, gender=Gender.male, smoking=False, pack_years=30)
    assert "lung" not in _types(intake)
    assert "years_since_quit" in missing_info(intake)
    assert "years_since_quit" not in missing_info(IntakeProfile(age=60, gender=Gender.male, smoking=False))


def test_never_smoker_still_not_eligible():
    assert "lung" not in _types(IntakeProfile(age=60, gender=Gender.male, smoking=False))


def test_personal_cancer_history_exclusion_comes_from_spec():
    from ai_core.tools.eligibility import load_exclusions

    assert load_exclusions() == ("personal_cancer_history",)
    result = evaluate(IntakeProfile(age=60, gender=Gender.male, personal_cancer_history=True, cirrhosis=True))
    assert result.evaluated and result.suggestions == []
    assert [r.cancer_type for r in result.risk_factors] == [CancerType.liver]


def test_spec_documents_requirements_and_draft_status():
    import json

    from ai_core.config import DATA_DIR

    spec = json.loads((DATA_DIR / "screening_rules.json").read_text(encoding="utf-8"))
    assert spec["review_status"] == "draft"
    used = {req for rule in spec["rules"] for req in rule.get("requires", [])}
    assert {"pack_years>=20", "smoked_within_15y"} <= set(spec["requirements"])
    assert "smoked_within_15y" in used


def test_text_extraction_reads_years_since_quit():
    from ai_core.tools.intake import from_text

    intake = from_text(IntakeProfile(), "Tôi nam 60 tuổi, hút 30 gói-năm, đã bỏ thuốc lá được 8 năm")
    assert intake.years_since_quit == 8 and intake.smoking is True
    assert "lung" in _types(intake)
    old = from_text(IntakeProfile(), "Tôi nam 60 tuổi, hút 30 gói-năm, cai thuốc 15 năm rồi")
    assert old.smoking is False and old.years_since_quit == 15 and "lung" not in _types(old)


def test_rule_excerpt_proves_method_interval_and_start_age():
    """Đoạn trích người dùng thấy phải chứng minh được điều luật nói, không chỉ trỏ đúng tài liệu (E2 lần 2)."""
    import re

    from ai_core.data_quality import _interval_texts
    from ai_core.text import fold

    alias = {"MRI": "cong huong tu"}
    for rule in load_rules():
        full = load_docs()[rule.doc_id].sections
        excerpt = rule.source.excerpt
        for name in (rule.section, *rule.extra_sections):
            assert full[name] in excerpt, f"{rule.id}: mục «{name}» bị cắt khỏi đoạn trích"
        text = fold(excerpt.replace("*", ""))
        claims = re.findall(r"\b[A-Z]{3,}\b", rule.method) + re.findall(r"mỗi \d+ năm|[\d-]+ năm/lần", rule.method)
        for claim in claims:
            assert alias.get(claim, fold(claim)) in text, f"{rule.id}: đoạn trích không có «{claim}»"
        if rule.interval_months:
            assert any(t in text for t in _interval_texts(rule.interval_months)), f"{rule.id}: thiếu chu kỳ"
        if rule.start_age:
            assert str(rule.start_age) in re.findall(r"\d+", text), f"{rule.id}: thiếu tuổi bắt đầu"


def test_liver_excerpt_defines_the_risk_groups_it_uses():
    for rule in load_rules():
        if rule.cancer_type == CancerType.liver:
            assert "Nhóm nguy cơ cao:" in rule.source.excerpt and "Nhóm nguy cơ rất cao:" in rule.source.excerpt


def test_breast_family_rule_excerpt_defines_first_degree_relative_as_high_risk():
    # E3 (25/12): "Vì có người thân (mẹ) mắc bệnh, chị thuộc nhóm nguy cơ cao" bị chấm unsupported vì đoạn trích chỉ có
    # lịch sàng lọc, không có định nghĩa nhóm nguy cơ cao của Bộ Y tế.
    from ai_core.text import fold

    rule = next(r for r in load_rules() if r.id == "breast_moh_high_risk_family")
    text = fold(rule.source.excerpt)
    assert "nguy co cao" in text and "bac 1" in text and "(me" in text


def test_one_source_per_document_so_sections_do_not_overwrite_each_other():
    result = evaluate(IntakeProfile(age=55, gender=Gender.male, cirrhosis=True, hepatitis_b_or_c=True))
    for s in result.suggestions:
        assert len({src.doc_id for src in s.sources}) == len(s.sources)
    colorectal = next(s for s in result.suggestions if s.cancer_type == CancerType.colorectal)
    assert "Phương pháp & khoảng cách" in colorectal.sources[0].section


def test_family_history_of_cancer_absent_in_that_sex_is_not_a_risk_factor():
    for gender, cancer in ((Gender.male, CancerType.cervical), (Gender.female, CancerType.prostate)):
        intake = IntakeProfile(age=45, gender=gender, family_history=[cancer])
        result = evaluate(intake)
        _, hint = triage(intake, RedFlagResult(detected=False), result.suggestions, result.risk_factors)
        assert result.risk_factors == []
        assert hint and service_for(cancer) not in hint.service_codes
        assert intake.family_history == [cancer]  # vẫn còn trong hồ sơ cho bác sĩ


def test_male_with_breast_family_history_is_referred_without_breast_screening_package():
    intake = IntakeProfile(age=30, gender=Gender.male, family_history=[CancerType.breast])
    result = evaluate(intake)
    [factor] = result.risk_factors
    assert factor.level == RiskLevel.elevated and "hiếm gặp ở nam" in factor.reasons[0]
    assert not any(s.cancer_type == CancerType.breast for s in result.suggestions)
    action, hint = triage(intake, RedFlagResult(detected=False), result.suggestions, result.risk_factors)
    assert action == NextAction.suggest_booking and hint.service_codes == ["general_screening"]


def test_risk_factors_that_apply_to_the_sex_are_kept():
    for gender, cancer, service in (
        (Gender.female, CancerType.breast, "breast_screening"),
        (Gender.female, CancerType.cervical, "cervical_screening"),
        (Gender.male, CancerType.prostate, "prostate_consult"),
    ):
        intake = IntakeProfile(age=45, gender=gender, family_history=[cancer])
        result = evaluate(intake)
        _, hint = triage(intake, RedFlagResult(detected=False), result.suggestions, result.risk_factors)
        assert [f.cancer_type for f in result.risk_factors] == [cancer] and service in hint.service_codes
