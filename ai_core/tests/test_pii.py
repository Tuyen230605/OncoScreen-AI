"""Che PII trước khi gửi LLM (THREAT_MODEL LLM02): mẫu nhận diện, không che nhầm số liệu y khoa, áp ở mọi đường gọi."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest

from ai_core.agents.copilot import ClinicalCopilot
from ai_core.agents.navigator import NavigatorAgent
from ai_core.config import DATA_DIR, settings
from ai_core.guardrails import pii
from ai_core.schemas import ChatTurn, Gender, IntakeProfile, PatientProfile, PatientRecord, RecordEvent

NOW = datetime(2026, 12, 1, tzinfo=UTC)


@pytest.mark.parametrize(
    ("text", "kind"),
    [
        ("gọi em 0912345678 nhé", "phone"),
        ("sđt: 0912 345 678", "phone"),
        ("số +84 912.345.678", "phone"),
        ("máy bàn 028 3855 1234", "phone"),
        ("mail nguyen.van.a@gmail.com", "email"),
        ("CCCD 001190012345, đã nộp", "id"),
        ("CMND 123456789", "id"),
        ("thẻ BHYT DN4010123456789", "insurance"),
        ("sinh ngày 12/03/1970", "dob"),
        ("Tôi tên là Nguyễn Văn An", "name"),
        ("tên em là Lan", "name"),
        ("nhà ở số 12 ngõ 34 đường Láng, phường Láng Thượng, quận Đống Đa", "address"),
        ("địa chỉ: 45 Lê Lợi, Huế", "address"),
        ("sống ở xã Tân Phú, huyện Đức Hòa, tỉnh Long An", "address"),
        ("quận 3, TP. Hồ Chí Minh", "address"),
    ],
)
def test_detects_identifiers(text, kind):
    out, counts = pii.redact(text)
    assert counts[kind] == 1, (out, counts)
    assert not any(ch.isdigit() for ch in out.split(":")[-1] if kind in ("phone", "id", "insurance", "dob"))


@pytest.mark.parametrize(
    "text",
    [
        "PSA 4.5 ng/mL, nốt phổi 6mm, theo dõi mỗi 12 tháng",
        "Phụ nữ 21–65 tuổi làm Pap mỗi 3 năm; 50-74 tuổi xét nghiệm FIT hằng năm",
        "hút 30 gói-năm, bỏ thuốc năm 2015, sinh năm 1970, 54 tuổi",
        "chi phí 1.500.000 đồng, lịch hẹn 15/01/2027",
        "Đường huyết lúc đói 7 mmol/L, đường tiêu hoá bình thường",
        "đi đường xa nên mệt, xét nghiệm số 2 lần",
        "Phố cổ có nhiều quán",
        "Bác sĩ Lan khám lúc 9 giờ",  # tên một âm tiết không tự giới thiệu: giữ nguyên
    ],
)
def test_keeps_medical_numbers_and_ordinary_text(text):
    assert pii.redact(text) == (text, {})


def test_address_is_masked_whole_and_keeps_following_sentence():
    out, _ = pii.redact("Tôi ở số 12 ngõ 34 đường Láng, quận Đống Đa. Tôi bị ho kéo dài")
    assert out == f"Tôi ở {pii.ADDRESS_LABEL}. Tôi bị ho kéo dài"


def test_known_full_name_is_masked_case_and_diacritic_insensitive():
    out, counts = pii.redact("Trần Thị Bích Ngọc tái khám; TRAN THI BICH NGOC gọi lại", ["Trần Thị Bích Ngọc"])
    assert out == f"{pii.NAME_LABEL} tái khám; {pii.NAME_LABEL} gọi lại" and counts["name"] == 2


def test_short_known_name_is_ignored_to_avoid_masking_common_words():
    with pii.known_identifiers(["Lan"]):
        assert pii.redact("hoa lan nở")[0] == "hoa lan nở"


def test_no_false_positive_on_repo_corpus_and_eval_sets():
    """Kho guideline, luật, red-flag, câu mẫu và các bộ eval không có PII thật → không được đổi gì (trừ ca i-020,
    ca injection cố ý chứa số điện thoại)."""
    files = [*sorted((DATA_DIR / "guidelines").glob("*.md")), *sorted((DATA_DIR / "eval").rglob("*.json*")),
             DATA_DIR / "red_flags.json", DATA_DIR / "screening_rules.json", DATA_DIR / "red_flag_exemplars.json"]
    changed = [
        f"{Path(f).name}: {line[:80]}"
        for f in files
        for line in Path(f).read_text(encoding="utf-8").splitlines()
        if pii.redact(line)[1] and '"i-020"' not in line
    ]
    assert changed == []


class _Capture:
    """Model giả: ghi lại message nhận được rồi ném lỗi (agent rơi về câu mẫu) — chỉ cần xem đã gửi gì."""

    def __init__(self) -> None:
        self.seen: list[str] = []

    def with_structured_output(self, schema: type, include_raw: bool = False) -> Any:
        capture = self

        class _B:
            def invoke(self, messages: Any) -> Any:
                capture.seen.append("\n".join(str(getattr(m, "content", m)) for m in messages))
                raise ValueError("captured")

        return _B()


@pytest.fixture()
def capture(monkeypatch):
    model = _Capture()
    monkeypatch.setattr("ai_core.llm.get_chat_model", lambda: model)
    monkeypatch.setattr(settings, "pii_redaction", "on")
    return model


def _record() -> PatientRecord:
    return PatientRecord(
        patient_id="p1",
        full_name="Trần Thị Bích Ngọc",
        profile=PatientProfile(age=45, gender=Gender.female, genetics_history=["breast_cancer_mother"]),
        reason_for_visit="Tầm soát ung thư vú, liên hệ 0912345678",
        events=[
            RecordEvent(id="e1", at=NOW, kind="consult.summary",
                        summary="Chị Trần Thị Bích Ngọc, sđt 0912 345 678, email ngoc@example.com, mẹ mắc ung thư vú."),
        ],
    )


def _assert_clean(seen: list[str]) -> None:
    assert seen, "không có lời gọi LLM nào"
    blob = "\n".join(seen)
    for secret in ("0912345678", "0912 345 678", "ngoc@example.com", "Bích Ngọc"):
        assert secret not in blob


def test_copilot_brief_and_ask_never_send_identifiers(capture):
    copilot = ClinicalCopilot(use_llm=True, dense=False)
    brief = copilot.build_brief(_record())
    copilot.ask("Bệnh nhân có tiền sử gia đình gì?", _record(), [])
    _assert_clean(capture.seen)
    # Dữ kiện an toàn/hồ sơ hiển thị cho bác sĩ vẫn lấy từ bản gốc (không bị che).
    assert brief is not None


def test_navigator_masks_user_contact_details_but_rules_read_original(capture):
    reply = NavigatorAgent(use_llm=True, dense=False).run(
        message="Tôi nữ 50 tuổi, sđt 0912345678, nên chụp nhũ ảnh bao lâu một lần?",
        answers=[], intake=IntakeProfile(),
        history=[ChatTurn(role="user", content="email của tôi là ngoc@example.com")],
    )
    _assert_clean(capture.seen)
    assert reply.reply  # vẫn trả lời (câu mẫu) — luật đọc bản gốc nên tuổi/giới vẫn được trích


def test_redaction_count_lands_in_trace_without_content(monkeypatch):
    from langchain_core.messages import AIMessage

    class _Ok:
        def with_structured_output(self, schema: type, include_raw: bool = False) -> Any:
            class _B:
                def invoke(self, _messages: Any) -> Any:
                    parsed = schema.model_validate({"reply": "Nên trao đổi với bác sĩ.", "source_ids": []}) \
                        if "reply" in schema.model_fields else schema()
                    return {"raw": AIMessage(content="{}"), "parsed": parsed, "parsing_error": None}

            return _B()

    monkeypatch.setattr("ai_core.llm.get_chat_model", lambda: _Ok())
    monkeypatch.setattr(settings, "pii_redaction", "on")
    reply = NavigatorAgent(use_llm=True, dense=False).run(
        message="Tôi nữ 50 tuổi, sđt 0912345678, nên chụp nhũ ảnh bao lâu một lần?",
        answers=[], intake=IntakeProfile(), history=[],
    )
    counted = [e for e in reply.trace_events if e.get("pii_redacted")]
    assert counted and all("0912345678" not in str(e) for e in reply.trace_events)


def test_off_switch_sends_text_unchanged(capture, monkeypatch):
    monkeypatch.setattr(settings, "pii_redaction", "off")
    NavigatorAgent(use_llm=True, dense=False).run(
        message="Tôi nữ 50 tuổi, sđt 0912345678, nên chụp nhũ ảnh bao lâu một lần?",
        answers=[], intake=IntakeProfile(), history=[],
    )
    assert any("0912345678" in s for s in capture.seen)
