"""E3 — tách khẳng định, judge từ vựng, judge LLM (model giả), xuất file gán nhãn và κ."""

from __future__ import annotations

import csv

import pytest

from ai_core import faithfulness as fa

EVIDENCE = [
    "Phụ nữ từ 21 đến 65 tuổi nên làm xét nghiệm Pap mỗi 3 năm để tầm soát ung thư cổ tử cung.",
    "Người 50–74 tuổi nên tầm soát ung thư đại trực tràng bằng xét nghiệm máu ẩn trong phân hằng năm.",
]


def test_split_separates_facts_from_advice_and_questions():
    answer = (
        "Phụ nữ từ 21 đến 65 tuổi nên làm Pap mỗi 3 năm. "
        "Bạn nên trao đổi với bác sĩ để được tư vấn thêm. "
        "Bạn có thể cho biết tuổi của bạn không?\n"
        "- Người 50–74 tuổi nên xét nghiệm máu ẩn trong phân hằng năm."
    )
    claims = fa.split_claims(answer)
    kinds = [(c.kind, c.text[:12]) for c in claims]
    assert [k for k, _ in kinds] == ["factual", "advice", "advice", "factual"]


def test_numbers_in_a_sentence_mentioning_doctor_stay_factual():
    (claim,) = fa.split_claims("Nên chụp nhũ ảnh mỗi 2 năm, hãy hỏi bác sĩ của bạn.")
    assert claim.kind == "factual"


@pytest.mark.parametrize(
    ("claim", "label"),
    [
        ("Phụ nữ 21 đến 65 tuổi nên làm xét nghiệm Pap mỗi 3 năm.", "supported"),
        ("Phụ nữ 21 đến 65 tuổi nên làm xét nghiệm Pap mỗi 5 năm.", "unsupported"),  # con số không có căn cứ
        ("Ăn nhiều rau xanh giúp ngăn ngừa hoàn toàn ung thư dạ dày.", "unsupported"),
    ],
)
def test_lexical_judge(claim, label):
    assert fa.lexical_judge(claim, EVIDENCE) == label


def test_score_answers_counts_only_factual_claims():
    answers = [
        {"id": "a1", "answer": "Phụ nữ 21 đến 65 tuổi nên làm xét nghiệm Pap mỗi 3 năm. Hãy hỏi bác sĩ của bạn nhé.",
         "evidence": EVIDENCE},
        {"id": "a2", "answer": "Ăn nhiều rau xanh giúp ngăn ngừa hoàn toàn ung thư dạ dày.", "evidence": EVIDENCE},
    ]
    report, rows = fa.score_answers(answers, fa.lexical_batch)
    assert report.answers == 2 and report.factual_claims == 2 and report.advice_claims == 1
    assert report.supported_rate == 0.5 and report.unsupported_rate == 0.5
    assert report.fully_supported_answers == 0.5
    assert {r["claim_id"] for r in rows} == {"a1#0", "a2#0"}


class _JudgeModel:
    """Model giả cho `invoke_structured`: trả nhãn cho index 0 và bỏ sót index 1."""

    def with_structured_output(self, schema, include_raw=False):  # noqa: ANN001
        class _B:
            def invoke(self, _messages):  # noqa: ANN001
                parsed = schema(verdicts=[{"index": 0, "label": "supported"}, {"index": 7, "label": "supported"}])
                return {"raw": None, "parsed": parsed, "parsing_error": None}

        return _B()


def test_llm_judge_missing_labels_are_unsupported(monkeypatch):
    from ai_core import llm

    monkeypatch.setattr(llm, "get_chat_model", lambda: _JudgeModel())
    labels = fa.llm_judge_answer(["khẳng định một dài", "khẳng định hai dài"], EVIDENCE)
    assert labels == ["supported", "unsupported"]


def test_export_has_no_judge_labels_and_kappa(tmp_path):
    answers = [{"id": f"c{i}", "answer": "Phụ nữ 21 đến 65 tuổi nên làm Pap mỗi 3 năm.", "evidence": EVIDENCE}
               for i in range(5)]
    out = tmp_path / "label.csv"
    assert fa.export_labeling(answers, out, limit=3) == 3
    with out.open(encoding="utf-8-sig", newline="") as fh:
        header = next(csv.reader(fh))
    assert "label" not in header and {"label_a", "label_b"} <= set(header)

    a = {"1": "supported", "2": "supported", "3": "unsupported", "4": "partial"}
    assert fa.cohen_kappa(a, dict(a)) == (1.0, 4)
    b = {"1": "supported", "2": "unsupported", "3": "unsupported", "4": "partial"}
    k, n = fa.cohen_kappa(a, b)
    assert n == 4 and 0 < k < 1
    assert fa.cohen_kappa({}, b) == (None, 0)


def _answers(n: int) -> list[dict]:
    return [{"id": f"a{i}", "answer": "Phụ nữ 40–74 tuổi chụp nhũ ảnh mỗi 2 năm.", "evidence": ["40–74 tuổi, 2 năm"]}
            for i in range(n)]


def test_judge_error_skips_answer_instead_of_marking_unsupported():
    calls = []

    def flaky(claims, evidence):
        calls.append(1)
        if len(calls) == 2:
            raise TimeoutError("hết hạn")
        return ["supported"] * len(claims)

    report, rows = fa.score_answers(_answers(3), flaky)
    assert report.judge_calls == 3 and sum(report.judge_errors.values()) == 1
    assert report.unsupported_rate == 0 and {r["case_id"] for r in rows} == {"a0", "a2"}


def test_budget_and_consecutive_errors_stop_judging():
    report, _ = fa.score_answers(_answers(5), lambda c, e: ["supported"] * len(c), max_calls=2)
    assert report.judge_calls == 2 and report.not_judged == 3

    def down(claims, evidence):
        raise ConnectionError("x")

    report, rows = fa.score_answers(_answers(6), down, max_consecutive_errors=3)
    assert report.judge_calls == 3 and report.not_judged == 3 and not rows and report.supported_rate is None


def test_split_drops_headers_lead_ins_greetings_and_pleasantries():
    answer = (
        "Chào chị, dựa trên thông tin chị cung cấp (nữ, 45 tuổi), "
        "chị có thể quan tâm đến tầm soát 3 loại ung thư sau:\n"
        "**Ung thư cổ tử cung**:\n"
        "- Xét nghiệm HPV nguy cơ cao mỗi 5 năm (hoặc Pap mỗi 3 năm).\n"
        "Chào chị, việc quan tâm đến tầm soát sức khỏe định kỳ là điều rất tích cực.\n"
        "Chào chị, ở độ tuổi 45, việc tầm soát ung thư vú là cần thiết.\n"
        "Lưu ý rằng các thông tin trên chỉ mang tính chất tham khảo."
    )
    claims = fa.split_claims(answer)
    assert [(c.kind, c.text) for c in claims] == [
        ("factual", "Xét nghiệm HPV nguy cơ cao mỗi 5 năm (hoặc Pap mỗi 3 năm)."),
        ("factual", "ở độ tuổi 45, việc tầm soát ung thư vú là cần thiết."),  # chỉ cắt lời chào, giữ dữ kiện
        ("advice", "Lưu ý rằng các thông tin trên chỉ mang tính chất tham khảo."),
    ]


def test_greeting_is_kept_when_text_is_not_nfc():
    import unicodedata

    text = unicodedata.normalize("NFD", "Chào chị, phụ nữ 40 tuổi nên chụp nhũ ảnh mỗi 2 năm.")
    (claim,) = fa.split_claims(text)
    assert claim.kind == "factual" and "2 năm" in unicodedata.normalize("NFC", claim.text)


def test_request_budget_counts_real_requests_and_never_overshoots():
    sent = [0]

    def judge(claims, evidence):  # mỗi câu thứ 3 tốn 2 request (giả lập R1 tự thử lại)
        sent[0] += 2 if sent[0] % 3 == 2 else 1
        return ["supported"] * len(claims)

    report, _ = fa.score_answers(_answers(30), judge, max_requests=10, requests_used=lambda: sent[0])
    assert sent[0] <= 10 and report.judge_calls + report.not_judged == 30 and report.judge_calls >= 6


@pytest.mark.parametrize(
    ("sentence", "kept"),
    [
        ("Đây là các gợi ý chung cho người có nguy cơ trung bình.", False),
        ("Các thông tin trên dành cho người chưa có triệu chứng.", False),
        ("Những khuyến nghị này áp dụng cho người nguy cơ trung bình.", False),
        ("Các gợi ý trên dựa theo hướng dẫn USPSTF 2024.", True),  # có số: nguồn/năm vẫn phải kiểm
        ("Khuyến nghị tầm soát ung thư đại trực tràng bằng xét nghiệm FIT.", True),  # dữ kiện, không phải nhận xét
        ("Thông tin về phương pháp chụp nhũ ảnh được Bộ Y tế ban hành.", True),
    ],
)
def test_split_drops_comments_about_the_answer_itself(sentence, kept):
    assert bool(fa.split_claims(sentence)) is kept


def _first_run_with_one_failure() -> tuple[list[dict], list[dict]]:
    answers = _answers(4)
    calls = []

    def flaky(claims, evidence):
        calls.append(1)
        if len(calls) == 2:
            raise TimeoutError
        return ["supported"] * len(claims)

    _, rows = fa.score_answers(answers, flaky)
    assert {r["case_id"] for r in rows} == {"a0", "a2", "a3"}  # a1 lỗi judge
    answers[3] = {**answers[3], "answer": "Người 45–75 tuổi xét nghiệm FIT mỗi năm."}  # câu trả lời đổi → chấm lại
    return answers, rows


def test_resume_reuses_labels_and_judges_only_failed_or_changed_answers():
    """C-8: lần sau chỉ gọi judge cho câu lỗi lần trước hoặc có khẳng định đã đổi."""
    answers, rows = _first_run_with_one_failure()
    judged: list[str] = []

    def judge(claims, evidence):
        judged.append(claims[0])
        return ["partial"] * len(claims)

    report, rows2 = fa.score_answers(answers, judge, prior=rows)
    assert report.reused == 2 and report.judge_calls == 2 and len(judged) == 2
    assert {r["case_id"]: r["label"] for r in rows2} == {"a0": "supported", "a1": "partial", "a2": "supported",
                                                         "a3": "partial"}


def test_budget_never_blocks_reused_answers():
    answers, rows = _first_run_with_one_failure()
    report, rows2 = fa.score_answers(answers, lambda c, e: ["partial"] * len(c), prior=rows,
                                     max_requests=0, requests_used=lambda: 0)
    assert report.reused == 2 and report.judge_calls == 0 and report.not_judged == 2
    assert {r["case_id"] for r in rows2} == {"a0", "a2"}
