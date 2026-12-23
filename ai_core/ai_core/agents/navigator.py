"""Navigator Agent — trợ lý tầm soát cho người dùng ẩn danh.

LangGraph:
    input_guard → update_intake ─┬─(red-flag)──────────────────────────────→ triage → END
                                 └→ eligibility ─┬─(có câu hỏi tự do)→ retrieve → respond → triage → END
                                                 └────────────────────────────→ respond → triage → END

- Red-flag (rule-based) ngắt luồng trước mọi bước LLM/RAG.
- Mốc tầm soát do eligibility engine (luật + nguồn) quyết định; LLM chỉ diễn giải.
- Câu trả lời LLM phải qua output guard (ngôn ngữ chẩn đoán, trích dẫn hợp lệ, con số có trong bằng chứng);
  vi phạm hoặc LLM lỗi → câu trả lời mẫu xác định (fail-safe).
"""

from __future__ import annotations

import json
import logging
import re
from typing import TypedDict

from langchain_core.messages import HumanMessage, SystemMessage
from langgraph.graph import END, StateGraph
from pydantic import BaseModel, Field

from ai_core.context import clip_history
from ai_core.guardrails.disclaimer import DISCLAIMER_VI
from ai_core.guardrails.injection import injection_reason
from ai_core.guardrails.safety import (
    generated_text_problem,
    is_out_of_scope_request,
    looks_like_prompt_injection,
    quantities,
    unsafe_output,
)
from ai_core.llm import GRAPH_RECURSION_LIMIT, turn_deadline
from ai_core.observability import new_trace_id, traced
from ai_core.prompts import INTAKE_EXTRACT_SYSTEM_PROMPT, NAVIGATOR_PROMPT, NAVIGATOR_SYSTEM_PROMPT
from ai_core.rag.retriever import (
    doc_meta,
    excluded_by_age,
    gender_filter,
    has_guideline,
    is_recommendation,
    retrieve,
)
from ai_core.schemas import (
    Answer,
    BookingHint,
    CancerType,
    ChatTurn,
    Gender,
    IntakeProfile,
    NavigatorReply,
    NextAction,
    RedFlagResult,
    RiskFactor,
    RiskLevel,
    ScreeningSuggestion,
    Source,
)
from ai_core.text import (
    expand_abbreviations,
    expand_synonyms,
    fold,
    is_explanation_question,
    mentioned_cancer_types,
    relevance_gate,
)
from ai_core.tools import intake as intake_tool
from ai_core.tools.eligibility import LABEL_VI, evaluate
from ai_core.tools.red_flag_detector import (
    codes_from_text,
    flags_for_codes,
    relative_codes_from_text,
    result_for_codes,
)
from ai_core.tools.semantic_red_flag import SemanticHit
from ai_core.tools.semantic_red_flag import get_detector as get_semantic_detector
from ai_core.tools.triage import triage

logger = logging.getLogger(__name__)
AGENT = "navigator"

_GENDER_VI = {Gender.female: "nữ", Gender.male: "nam", Gender.other: "giới tính khác"}
_MISSING_VI = {
    "age": "tuổi",
    "gender": "giới tính",
    "pack_years": "số gói-năm đã hút (số gói/ngày × số năm)",
    "years_since_quit": "đã bỏ thuốc được bao nhiêu năm",
}
ABSTAIN_VI = (
    "Mình chưa đủ thông tin từ các hướng dẫn hiện có để trả lời chính xác câu hỏi này; "
    "bạn nên trao đổi trực tiếp với bác sĩ."
)


class NavigatorState(TypedDict, total=False):
    message: str | None
    answers: list[Answer]
    history: list[ChatTurn]
    intake: IntakeProfile
    trace_id: str
    trace_events: list[dict]
    out_of_scope: bool
    injection: bool
    red_flag: RedFlagResult
    relative_flags: list[str]
    missing: list[str]
    suggestions: list[ScreeningSuggestion]
    risk_factors: list[RiskFactor]
    evaluated: bool
    sources: list[Source]
    reply: str
    reply_sources: list[Source]
    insufficient: bool
    next_action: NextAction
    booking_hint: BookingHint | None
    deadline: float  # R1: mốc time.monotonic() hết ngân sách gọi LLM của lượt


class _ExtractedIntake(BaseModel):
    """Chỉ trích xuất điều người dùng NÓI RÕ; không suy đoán."""

    age: int | None = Field(default=None, ge=0, le=120)
    gender: Gender | None = None
    smoking: bool | None = None
    pack_years: float | None = Field(default=None, ge=0)
    years_since_quit: float | None = Field(default=None, ge=0, le=100)
    hepatitis_b_or_c: bool | None = None


class _DraftReply(BaseModel):
    reply: str
    source_ids: list[str] = Field(default_factory=list)
    insufficient_evidence: bool = False


PATIENT_AUDIENCE = {"patient"}
AVERAGE_RISK_LEVELS = {"average", "elevated"}
# Câu hỏi nói thẳng về nhóm nguy cơ cao → được dùng tài liệu nguy cơ cao dù intake chưa ghi nhận yếu tố nguy cơ.
_HIGH_RISK_TOPIC = re.compile(
    r"\b(brca[12]?|lynch|fap|dot bien|di truyen|gen|xo gan|viem gan|nguy co cao|hoi chung|da polyp|polyp tuyen)\b"
)


# Bằng chứng trong lời người dùng cho từng trường LLM trích xuất (LLM thật từng bịa "hút thuốc 25 gói-năm" cho câu hỏi
# về chụp nhũ ảnh). So khớp giới trên văn bản có dấu: bỏ dấu thì "năm" → "nam".
_SMOKING_EVIDENCE = re.compile(r"\b(hut thuoc|thuoc la|thuoc lao|xi ga|goi.?nam|bo thuoc|cai thuoc|hut)\b")
_QUIT_EVIDENCE = re.compile(r"\b(bo|cai|ngung|dung)( hut)? thuoc\b")
_HEPATITIS_EVIDENCE = re.compile(r"\b(viem gan|hbv|hcv)\b")
_FEMALE_EVIDENCE = re.compile(r"(?<!\w)(nữ|phụ nữ|con gái|đàn bà|nu|phu nu)(?!\w)")
_MALE_EVIDENCE = re.compile(r"(?<!\w)(nam|đàn ông|con trai|nam giới|dan ong)(?!\w)")


_DIGIT_WORDS = {"mot": 1, "hai": 2, "ba": 3, "bon": 4, "tu": 4, "nam": 5, "lam": 5, "sau": 6, "bay": 7, "tam": 8,
                "chin": 9}
_NOT_AGE_UNITS = {"nam", "goi", "thang", "kg", "lan", "ngay", "tuan", "cm", "ml", "dieu", "bao", "lit"}


def _age_mentions(folded: str) -> set[int]:
    """Các số có thể là tuổi trong câu (chữ số hoặc viết bằng chữ "bốn mươi bảy"), bỏ số đi kèm đơn vị khác
    ("hút thuốc 25 năm", "giảm 6 kg") để LLM không biến chúng thành tuổi."""
    words = re.findall(r"[a-z0-9]+", folded)
    out: set[int] = set()
    i = 0
    while i < len(words):
        w = words[i]
        value, j = None, i + 1
        if w.isdigit():
            value = int(w)
        elif w in _DIGIT_WORDS and j < len(words) and words[j] == "muoi":
            value, j = _DIGIT_WORDS[w] * 10, j + 1
            if j < len(words) and words[j] in _DIGIT_WORDS:
                value, j = value + _DIGIT_WORDS[words[j]], j + 1
        if value is not None and not (j < len(words) and words[j] in _NOT_AGE_UNITS):
            out.add(value)
        i = j if value is not None else i + 1
    return out


def ground_extraction(extracted: IntakeProfile, message: str) -> tuple[IntakeProfile, set[str]]:
    """Chỉ giữ trường LLM trích xuất có bằng chứng trong câu gốc; trả (intake đã lọc, tên các trường bị bỏ)."""
    import unicodedata

    folded = fold(message)
    lowered = unicodedata.normalize("NFC", message).casefold()
    numbers = set(re.findall(r"\d+(?:[.,]\d+)?", message))
    data = extracted.model_dump()
    dropped: set[str] = set()

    def drop(field: str) -> None:
        if data.get(field) is not None:
            data[field] = None
            dropped.add(field)

    if data.get("age") is not None and data["age"] not in _age_mentions(folded):
        drop("age")
    gender = data.get("gender")
    if gender is not None:
        evidence = {"female": _FEMALE_EVIDENCE, "male": _MALE_EVIDENCE}.get(getattr(gender, "value", gender))
        if evidence is None or not evidence.search(lowered):
            drop("gender")
    if data.get("smoking") is not None and not _SMOKING_EVIDENCE.search(folded):
        drop("smoking")
    pack_years = data.get("pack_years")
    if pack_years is not None and not (
        _SMOKING_EVIDENCE.search(folded) and f"{pack_years:g}" in {n.replace(",", ".") for n in numbers}
    ):
        drop("pack_years")
    quit_years = data.get("years_since_quit")
    if quit_years is not None and not (
        _QUIT_EVIDENCE.search(folded) and f"{quit_years:g}" in {n.replace(",", ".") for n in numbers}
    ):
        drop("years_since_quit")
    if data.get("hepatitis_b_or_c") is not None and not _HEPATITIS_EVIDENCE.search(folded):
        drop("hepatitis_b_or_c")
    return IntakeProfile.model_validate(data), dropped


# Câu khẳng định khuyến nghị ("bạn nên tầm soát/chụp…") cần nguồn; câu hỏi ("nên tầm soát loại nào?") thì không.
_RECOMMENDS = re.compile(r"\bnen (\w+ ){0,2}(tam soat|sang loc|chup|xet nghiem|noi soi|sieu am|kham|lam)\b")
_QUESTION_WORDS = re.compile(r"\b(nao|gi|khong|chua|bao nhieu|the nao|ra sao)\b")


def _is_clarifying_question(reply: str, state: NavigatorState) -> bool:
    """Câu trả lời chỉ hỏi lại thông tin còn thiếu: có câu hỏi, không con số, không câu khẳng định khuyến nghị."""
    if not state.get("missing") or "?" not in reply or quantities(reply):
        return False
    for sentence in re.split(r"[.!?\n]+", fold(reply)):
        if _RECOMMENDS.search(sentence) and not _QUESTION_WORDS.search(sentence):
            return False
    return True


def _reply_evidence(state: NavigatorState, allowed: dict[str, Source]) -> tuple[dict[str, list[str]], list[str]]:
    """Bằng chứng để đối chiếu con số trong câu trả lời LLM, tách theo loại ung thư (guardrail theo ngữ cảnh).

    - Tài liệu: TOÀN VĂN mục được trích (không chỉ 800 ký tự đầu của excerpt).
    - Gợi ý của luật: viết thành câu có đơn vị ("mỗi 12 tháng, từ 40 tuổi").
    - Chung: lời người dùng, tuổi/gói-năm trong intake, tên + mã các nguồn được phép trích.
    """
    from ai_core.rag.corpus import load_docs

    docs = load_docs()
    by_type: dict[str, list[str]] = {}
    general = [state.get("message") or ""]
    intake = state["intake"]
    if intake.age is not None:
        general.append(f"{intake.age} tuổi")
    if intake.pack_years is not None:
        general.append(f"{intake.pack_years:g} gói-năm")
    for doc_id, src in allowed.items():
        doc = docs.get(doc_id)
        cancer_type = str(doc.meta.get("cancer_type")) if doc else "other"
        text = doc.sections.get(src.section, src.excerpt) if doc else src.excerpt
        by_type.setdefault(cancer_type, []).append(text)
        general.append(f"{src.title} ({doc_id})")
    for s in state.get("suggestions", []):
        parts = [s.method]
        if s.interval_months:
            parts.append(f"mỗi {s.interval_months} tháng")
        if s.start_age:
            parts.append(f"từ {s.start_age} tuổi")
        parts.append(s.applies_because)
        if s.note:
            parts.append(s.note)
        by_type.setdefault(s.cancer_type.value, []).append(", ".join(parts))
    return by_type, general


def strip_source_ids(text: str, allowed: dict[str, Source]) -> str:
    """Bỏ mã tài liệu LLM chép vào câu trả lời ("(nguồn: `breast_moh_2025`)") — nguồn đã hiển thị riêng kèm tên."""
    if not allowed:
        return text
    ids = "|".join(re.escape(d) for d in sorted(allowed, key=len, reverse=True))
    text = re.sub(rf"\s*\([^()]*?\b(?:{ids})\b[^()]*\)", "", text)  # cả cụm ngoặc chứa mã
    text = re.sub(rf"`?\b(?:{ids})\b`?", "", text)
    text = re.sub(r"[ \t]+([.,;:])", r"\1", text)
    return re.sub(r"[ \t]{2,}", " ", text).strip()


def has_risk_context(intake: IntakeProfile, message: str) -> bool:
    """Có yếu tố nguy cơ đã ghi nhận, hoặc câu hỏi nói về nhóm nguy cơ cao."""
    if intake.family_history or intake.personal_cancer_history or intake.smoking:
        return True
    if intake.hepatitis_b_or_c or intake.cirrhosis:
        return True
    return bool(_HIGH_RISK_TOPIC.search(fold(message)))


def interval_vi(months: int | None) -> str:
    if months is None:
        return "tần suất do bác sĩ cùng bạn quyết định"
    if months % 12 == 0:
        years = months // 12
        return "mỗi năm" if years == 1 else f"mỗi {years} năm"
    return f"mỗi {months} tháng"


def summarize_suggestions(suggestions: list[ScreeningSuggestion]) -> list[str]:
    lines = []
    for s in suggestions:
        label = LABEL_VI[s.cancer_type].capitalize()
        line = f"• {label}: {s.method}, {interval_vi(s.interval_months)} ({s.applies_because})."
        if s.note:
            line += f" Lưu ý: {s.note}"
        lines.append(line)
    return lines


def _split_symptom_codes(history: list[ChatTurn], message: str, known: list[str]) -> list[str]:
    """S2: triệu chứng kể tách qua hai lượt ("Em sờ thấy" ⏎ "một cục cứng ở ngực") — quét lượt người dùng liền trước
    ghép với tin nhắn hiện tại. Chỉ ghép MỘT lượt trước để hạn chế ghép nhầm hai ý không liên quan."""
    previous = next((t.content for t in reversed(history) if t.role == "user"), None)
    if not previous:
        return []
    combined = codes_from_text(f"{expand_abbreviations(previous)} {message}")
    return [c for c in combined if c not in known]


def _semantic_symptom(history: list[ChatTurn], message: str) -> SemanticHit | None:
    """Tin nhắn hiện tại, có ngữ cảnh là lượt người dùng liền trước (như `_split_symptom_codes`)."""
    detector = get_semantic_detector()
    if detector is None:
        return None
    previous = next((t.content for t in reversed(history) if t.role == "user"), None)
    return detector.detect(message, context=previous)


class NavigatorAgent:
    def __init__(self, use_llm: bool = True, dense: bool = True) -> None:
        self.use_llm = use_llm
        self.dense = dense
        self._graph = self._build()

    # ------------------------------------------------------------------ graph

    def _build(self):
        g = StateGraph(NavigatorState)
        for name, fn in [
            ("input_guard", self._input_guard),
            ("update_intake", self._update_intake),
            ("eligibility", self._eligibility),
            ("retrieve", self._retrieve),
            ("respond", self._respond),
            ("triage", self._triage),
        ]:
            g.add_node(name, traced(AGENT, name, fn))
        g.set_entry_point("input_guard")
        g.add_edge("input_guard", "update_intake")
        g.add_conditional_edges(
            "update_intake",
            lambda s: "triage" if s["red_flag"].detected else "eligibility",
            {"triage": "triage", "eligibility": "eligibility"},
        )
        g.add_conditional_edges(
            "eligibility",
            lambda s: "retrieve" if s.get("message") and not s.get("out_of_scope") else "respond",
            {"retrieve": "retrieve", "respond": "respond"},
        )
        g.add_edge("retrieve", "respond")
        g.add_edge("respond", "triage")
        g.add_edge("triage", END)
        return g.compile()

    def run(
        self,
        *,
        message: str | None,
        answers: list[Answer],
        intake: IntakeProfile,
        history: list[ChatTurn],
    ) -> NavigatorReply:
        state = self._graph.invoke(
            NavigatorState(
                # Chuẩn hoá viết tắt ("K vú", "VGB", "45t") trước mọi bước: intake, red-flag, truy xuất.
                message=expand_abbreviations((message or "").strip()) or None,
                answers=answers,
                # Lượt cũ có dấu hiệu injection không được đưa vào prompt (chống injection qua lịch sử).
                # C1: giữ các lượt gần nhất vừa ngân sách token (red-flag nằm ở intake, không phụ thuộc lịch sử).
                history=clip_history([t for t in history if not injection_reason(t.content)]),
                intake=intake,
                trace_id=new_trace_id("nav"),
                trace_events=[],
                sources=[],
                deadline=turn_deadline(),
            ),
            config={"recursion_limit": GRAPH_RECURSION_LIMIT},
        )
        return NavigatorReply(
            reply=state["reply"],
            sources=state.get("reply_sources", []),
            intake=state["intake"],
            missing_info=state.get("missing", []),
            suggestions=state.get("suggestions", []),
            risk_factors=state.get("risk_factors", []),
            red_flag=state["red_flag"],
            next_action=state["next_action"],
            booking_hint=state.get("booking_hint"),
            insufficient_evidence=state.get("insufficient", False),
            disclaimer=DISCLAIMER_VI,
            trace_id=state["trace_id"],
            trace_events=state.get("trace_events", []),
        )

    # ------------------------------------------------------------------ nodes

    def _input_guard(self, state: NavigatorState) -> dict:
        message = state.get("message") or ""
        out_of_scope = bool(message) and is_out_of_scope_request(message)
        injection = bool(message) and looks_like_prompt_injection(message)
        return {
            "out_of_scope": out_of_scope,
            "injection": injection,
            "trace_attrs": {
                "out_of_scope": out_of_scope,
                "injection_suspected": injection,
                "has_message": bool(message),
            },
        }

    def _update_intake(self, state: NavigatorState) -> dict:
        intake = intake_tool.from_answers(state["intake"], state.get("answers", []))
        extractor = "rules"
        message = state.get("message")
        multi_turn_codes: list[str] = []
        if message:
            intake = intake_tool.from_text(intake, message)
            multi_turn_codes = _split_symptom_codes(state.get("history", []), message, intake.symptom_codes)
            if multi_turn_codes:
                intake = intake.model_copy(update={"symptom_codes": [*intake.symptom_codes, *multi_turn_codes]})
        semantic = None
        if message and not result_for_codes(intake.symptom_codes).detected:
            # Lớp 2 (Q12-b): luật không bắt được → so khớp ngữ nghĩa; chỉ được THÊM cờ.
            semantic = _semantic_symptom(state.get("history", []), message)
            if semantic is not None:
                intake = intake.model_copy(update={"symptom_codes": [*intake.symptom_codes, semantic.code]})
        # Red-flag tính từ luật TRƯỚC mọi lời gọi LLM (S3): có cờ thì không gọi LLM trích xuất.
        red_flag = result_for_codes(intake.symptom_codes)
        extract_error: str | None = None
        if (
            message
            and self.use_llm
            and not red_flag.detected
            and not state.get("injection")
            and intake_tool.missing_info(intake)
        ):
            extracted, extract_error = self._llm_extract(message, state["trace_id"], state.get("deadline"))
            if extracted is not None:
                extracted, dropped = ground_extraction(extracted, message)
                if dropped:
                    logger.warning(
                        "intake_llm_ungrounded trace_id=%s fields=%s", state["trace_id"], ",".join(sorted(dropped))
                    )
                intake = intake_tool.merge(intake, extracted)
                extractor = "rules+llm"
        attrs: dict = {"extractor": extractor, "red_flag": red_flag.detected}
        if multi_turn_codes:
            attrs["red_flag_multi_turn"] = True
        if semantic is not None:
            attrs["red_flag_layer"] = "semantic"
            attrs["semantic_similarity"] = round(semantic.similarity, 3)
            attrs["semantic_margin"] = round(semantic.margin, 3)
        if extract_error:
            attrs["llm_error_type"] = extract_error
        return {
            "intake": intake,
            "red_flag": red_flag,
            "relative_flags": relative_codes_from_text(message) if message else [],
            "missing": intake_tool.missing_info(intake),
            "trace_attrs": attrs,
        }

    def _eligibility(self, state: NavigatorState) -> dict:
        result = evaluate(state["intake"])
        return {
            "suggestions": result.suggestions,
            "risk_factors": result.risk_factors,
            "evaluated": result.evaluated,
            "trace_attrs": {"suggestion_count": len(result.suggestions), "evaluated": result.evaluated},
        }

    def _retrieve(self, state: NavigatorState) -> dict:
        """Lọc metadata trước khi tìm (docs/05_AGENT_RELIABILITY.md §3.3).

        - Đối tượng: chỉ tài liệu cho người dân (`audience` patient/any — luôn tiếng Việt).
        - Giới ∈ {g, any}; tuổi trong [min_age, max_age].
        - Nguy cơ: chưa ghi nhận yếu tố nguy cơ và câu hỏi không nói về nhóm nguy cơ cao → bỏ tài liệu
          `risk_level: high` (tránh trả lời "nữ 45 tuổi chụp nhũ ảnh bao lâu" bằng phác đồ cho người mang BRCA).
        Hai quy tắc nới (vẫn giữ lọc giới + đối tượng): tài liệu liên quan nhất bị loại *chỉ vì tuổi* (câu hỏi về
        mốc tuổi sắp tới), hoặc bị loại vì nguy cơ mà không có tài liệu nguy cơ trung bình cùng loại ung thư.
        """
        gate = relevance_gate(state.get("message") or "")
        if gate:
            # Q7: câu hỏi ngoài miền/ngoài kho → không trích đoạn guideline (gợi ý theo luật vẫn giữ nguồn của luật).
            return {"sources": [], "trace_attrs": {"source_count": 0, "relevance_gate": gate.split(":")[0]}}
        topics = " ".join(LABEL_VI[s.cancer_type] for s in state.get("suggestions", []))
        query = expand_synonyms(f"{state['message']} {topics}".strip())
        intake = state["intake"]
        gender = gender_filter(intake.gender)
        open_risk = has_risk_context(intake, state.get("message") or "")
        risk_levels = None if open_risk else AVERAGE_RISK_LEVELS
        # Câu hỏi nhắc rõ loại ung thư → chỉ lấy nguồn của loại đó (+ tổng quan), tránh lấy nhầm mục "tác hại" của
        # loại ung thư khác.
        named = {CancerType(c) for c in mentioned_cancer_types(state.get("message") or "")}
        common = {
            "gender": gender,
            "audiences": PATIENT_AUDIENCE,
            "cancer_types": named or None,
            "dense": self.dense,
            # Câu hỏi về cách làm/chuẩn bị/tác hại: bài giải thích liên quan nhất đứng đầu (không xếp guideline lên).
            "prefer_recommendation": not is_explanation_question(state.get("message") or ""),
        }
        result = retrieve(query, age=intake.age, risk_levels=risk_levels, **common)
        age_filter = "applied" if intake.age is not None else "unknown"
        risk_filter = "open" if open_risk else "applied"
        if intake.age is not None or not open_risk:
            broad = retrieve(query, **common)  # chỉ lọc giới + đối tượng (+ loại ung thư được nhắc)

            def allowed(meta: dict) -> bool:
                return open_risk or meta.get("risk_level") in AVERAGE_RISK_LEVELS | {"any"}

            # Chỉ xét guideline của một loại ung thư cụ thể (bỏ bài giáo dục và tài liệu tổng quan "other").
            specific = [
                (s.doc_id, m)
                for s in broad.sources
                if is_recommendation(m := doc_meta(s.doc_id)) and m.get("cancer_type") != "other"
            ]
            # Nới tuổi: guideline phù hợp nhóm nguy cơ, liên quan nhất, bị loại CHỈ vì tuổi (câu hỏi về mốc tuổi tới).
            best_allowed = next((doc_id for doc_id, m in specific if allowed(m)), None)
            # Chỉ nới khi câu hỏi nhắc rõ một loại ung thư (tên hoặc phương pháp: "nội soi đại tràng", "nhũ ảnh");
            # câu hỏi chung "Tôi nên tầm soát những gì?" giữ lọc tuổi.
            relax_age = bool(
                intake.age is not None and named and best_allowed and excluded_by_age(best_allowed, intake.age)
            )
            # Nới nguy cơ: loại ung thư được hỏi KHÔNG có guideline nguy cơ trung bình nào trong kho (vd. phổi, gan) —
            # dựa trên sự tồn tại trong kho thay vì thứ hạng, để không dao động theo cách đặt câu hỏi.
            # Loại ung thư cần xét: loại người hỏi nhắc rõ, nếu không thì loại của guideline liên quan nhất.
            check_types = {c.value for c in named} or ({specific[0][1].get("cancer_type")} if specific else set())
            relax_risk = bool(
                not open_risk
                and any(
                    not has_guideline(t, gender=gender, audiences=PATIENT_AUDIENCE, risk_levels=risk_levels)
                    for t in check_types
                )
            )
            if relax_age or relax_risk:
                result = retrieve(
                    query,
                    age=None if relax_age else intake.age,
                    risk_levels=None if relax_risk else risk_levels,
                    **common,
                )
                age_filter = "relaxed" if relax_age else age_filter
                risk_filter = "relaxed" if relax_risk else risk_filter
        return {
            "sources": result.sources,
            "trace_attrs": {
                "source_count": len(result.sources),
                "mode": result.mode,
                "dense": result.dense_status,
                "gender_filter": gender is not None,
                "age_filter": age_filter,
                "risk_filter": risk_filter,
                "topic_filter": bool(named),
            },
        }

    def _respond(self, state: NavigatorState) -> dict:
        template, template_sources, insufficient = self._template(state)
        note = self._relative_note(state)
        if not (self.use_llm and state.get("message")) or state.get("out_of_scope") or state.get("injection"):
            return {
                "reply": note + template,
                "reply_sources": template_sources,
                "insufficient": insufficient,
                "trace_attrs": {"generator": "template"},
            }
        draft, problem, error_type = self._llm_reply(state)
        if draft is None and problem == "insufficient_evidence":
            # LLM tự nhận thiếu căn cứ → câu trả lời mẫu xác định, không dùng văn bản LLM.
            return {
                "reply": note + ABSTAIN_VI + "\n" + template,
                "reply_sources": template_sources,
                "insufficient": True,
                "trace_attrs": {"generator": "template_abstain", "guard": problem},
            }
        if draft is None:
            return {
                "reply": note + template,
                "reply_sources": template_sources,
                "insufficient": insufficient,
                "trace_attrs": {"generator": "template_fallback", "guard": problem}
                | ({"llm_error_type": error_type} if error_type else {}),
            }
        reply, sources = draft
        return {
            "reply": note + reply,
            "reply_sources": sources,
            "insufficient": False,
            "trace_attrs": {"generator": "llm", "guard": problem, "cited": len(sources)},
        }

    def _triage(self, state: NavigatorState) -> dict:
        red_flag = state["red_flag"]
        action, hint = triage(state["intake"], red_flag, state.get("suggestions", []), state.get("risk_factors", []))
        out: dict = {"next_action": action, "booking_hint": hint, "trace_attrs": {"next_action": action.value}}
        if red_flag.detected:
            lines = [red_flag.message or ""] + [f"• {f.symptom}: {f.advice}" for f in red_flag.flags]
            lines.append(
                "Bạn có thể tạo tài khoản để đặt lịch khám ưu tiên, hoặc đến cơ sở y tế gần nhất. "
                "Nếu triệu chứng nặng lên đột ngột, hãy gọi cấp cứu 115."
            )
            out.update(reply="\n".join(lines), reply_sources=[], suggestions=[], insufficient=False)
        return out

    # ------------------------------------------------------------------ helpers

    @staticmethod
    def _relative_note(state: NavigatorState) -> str:
        """Người dùng kể dấu hiệu cảnh báo của NGƯỜI THÂN: không ngắt luồng của người dùng,
        nhưng nhắc người thân đi khám sớm."""
        flags = flags_for_codes(state.get("relative_flags", []))
        if not flags:
            return ""
        symptoms = ", ".join(f.symptom.lower() for f in flags)
        return (
            f"Bạn có nhắc tới dấu hiệu ở người thân ({symptoms}): người thân nên được bác sĩ khám sớm, "
            "không chờ lịch tầm soát định kỳ.\n"
        )

    def _template(self, state: NavigatorState) -> tuple[str, list[Source], bool]:
        intake: IntakeProfile = state["intake"]
        suggestions = state.get("suggestions", [])
        risk_factors = state.get("risk_factors", [])
        missing = state.get("missing", [])
        message = state.get("message")
        parts: list[str] = []
        sources: list[Source] = [src for s in suggestions for src in s.sources]

        if state.get("out_of_scope"):
            parts.append(
                "Mình không thể chẩn đoán, đọc kết quả xét nghiệm/hình ảnh hay tư vấn điều trị — việc này cần bác sĩ "
                "đánh giá trực tiếp. Bạn có thể đặt lịch để được bác sĩ tư vấn."
            )
        if suggestions:
            who = f"{_GENDER_VI.get(intake.gender, '')}, {intake.age} tuổi".strip(", ")
            parts.append(f"Với thông tin bạn cung cấp ({who}), các hướng dẫn tầm soát hiện có gợi ý:")
            parts.extend(summarize_suggestions(suggestions))
        elif state.get("evaluated") and not intake.personal_cancer_history:
            parts.append(
                "Với độ tuổi và giới tính hiện tại, bộ hướng dẫn của hệ thống chưa có mốc tầm soát định kỳ nào "
                "áp dụng cho bạn."
            )
        if intake.personal_cancer_history:
            parts.append(
                "Bạn cho biết đã từng được chẩn đoán ung thư: các mốc tầm soát cho người chưa mắc bệnh không áp dụng; "
                "kế hoạch theo dõi cần bác sĩ chuyên khoa ung bướu xây dựng."
            )
        covered = {s.cancer_type for s in suggestions}
        for factor in risk_factors:
            if factor.level != RiskLevel.average and factor.cancer_type not in covered:
                parts.append(
                    f"Bạn có yếu tố cần lưu ý ({'; '.join(factor.reasons).lower()}) — nên trao đổi với bác sĩ về "
                    f"thời điểm và phương pháp tầm soát {LABEL_VI[factor.cancer_type]} phù hợp."
                )
        retrieved = [s for s in state.get("sources", []) if s.doc_id not in {x.doc_id for x in sources}]
        if message and not state.get("out_of_scope") and retrieved:
            top = retrieved[0]
            # Dòng nội dung đầu tiên: chunk bắt đầu bằng dòng tiêu đề "## <mục>" — không phải nội dung trả lời.
            lines = [ln.strip() for ln in top.excerpt.splitlines() if ln.strip() and not ln.lstrip().startswith("#")]
            excerpt = (lines[0] if lines else top.excerpt)[:300]
            parts.append(f"Thông tin liên quan từ {top.title} ({top.section}): {excerpt}")
            sources.append(top)
        if missing:
            parts.append(
                f"Để gợi ý chính xác hơn, bạn cho mình biết thêm {', '.join(_MISSING_VI[m] for m in missing)} nhé?"
            )
        if not parts:
            parts.append(
                "Mình là trợ lý tầm soát ung thư. Bạn có thể hỏi về loại ung thư nên tầm soát, thời điểm bắt đầu "
                "và tần suất; hoặc làm bảng hỏi nhanh để nhận gợi ý theo tuổi, giới và yếu tố nguy cơ."
            )
        insufficient = bool(message) and not state.get("out_of_scope") and not sources
        return "\n".join(parts), sources, insufficient

    def _llm_extract(
        self, message: str, trace_id: str, deadline: float | None = None
    ) -> tuple[IntakeProfile | None, str | None]:
        """Trả `(hồ sơ trích xuất | None, nhãn lỗi LLM | None)`."""
        from ai_core.llm import classify_llm_error, invoke_structured

        try:
            raw = invoke_structured(
                _ExtractedIntake,
                [
                    SystemMessage(content=INTAKE_EXTRACT_SYSTEM_PROMPT),
                    HumanMessage(content=message),
                ],
                deadline,
            )
            data = _ExtractedIntake.model_validate(raw)
        except Exception as exc:  # noqa: BLE001 — trích xuất LLM chỉ là bổ trợ cho luật
            kind = classify_llm_error(exc)
            logger.warning(
                "intake_llm_unavailable trace_id=%s error_type=%s llm_error_type=%s",
                trace_id,
                type(exc).__name__,
                kind,
            )
            return None, kind
        return IntakeProfile(**data.model_dump()), None

    def _llm_reply(self, state: NavigatorState) -> tuple[tuple[str, list[Source]] | None, str, str | None]:
        """Trả `(bản nháp | None, kết quả guard, nhãn lỗi LLM | None)`."""
        from ai_core.llm import classify_llm_error, invoke_structured

        suggestions = state.get("suggestions", [])
        allowed = {src.doc_id: src for s in suggestions for src in s.sources}
        for src in state.get("sources", []):
            allowed.setdefault(src.doc_id, src)
        intake_json = json.dumps(state["intake"].model_dump(mode="json"), ensure_ascii=False)
        suggestions_json = json.dumps(
            [s.model_dump(mode="json", exclude={"sources"}) for s in suggestions], ensure_ascii=False
        )
        prompt = NAVIGATOR_PROMPT.format(
            intake=intake_json,
            missing=", ".join(state.get("missing", [])) or "không",
            suggestions=suggestions_json,
            risk_factors=json.dumps(
                [f.model_dump(mode="json") for f in state.get("risk_factors", [])], ensure_ascii=False
            ),
            sources=json.dumps([s.model_dump(mode="json") for s in allowed.values()], ensure_ascii=False),
            # S1: lượt cũ có dấu hiệu chỉ dẫn cho AI không vào prompt (trước đây chỉ lọc ở bước trích xuất intake).
            history=json.dumps(
                [t.model_dump() for t in state.get("history", []) if not injection_reason(t.content)],
                ensure_ascii=False,
            ),
            message=state["message"],
        )
        try:
            draft = _DraftReply.model_validate(
                invoke_structured(
                    _DraftReply,
                    [SystemMessage(content=NAVIGATOR_SYSTEM_PROMPT), HumanMessage(content=prompt)],
                    state.get("deadline"),
                )
            )
        except Exception as exc:  # noqa: BLE001 — LLM lỗi → câu trả lời mẫu
            kind = classify_llm_error(exc)
            logger.warning(
                "navigator_llm_unavailable trace_id=%s error_type=%s llm_error_type=%s",
                state["trace_id"],
                type(exc).__name__,
                kind,
            )
            return None, "llm_error", kind
        reply = draft.reply.strip()
        citations = [allowed[d] for d in dict.fromkeys(draft.source_ids) if d in allowed]
        if not reply:
            return None, "empty", None
        if problem := unsafe_output(reply):  # chữ nước ngoài / chẩn đoán / tư vấn điều trị / diễn giải kết quả
            return None, problem, None
        if draft.insufficient_evidence:
            return None, "insufficient_evidence", None
        if not citations:
            if _is_clarifying_question(reply, state):
                # Hỏi lại thông tin còn thiếu, không khẳng định gì → không cần nguồn (đo với LLM thật 29/11/2026:
                # câu "bạn bao nhiêu tuổi, giới tính gì?" bị loại vì "uncited").
                return (strip_source_ids(reply, allowed), []), "pass_clarify", None
            return None, "uncited", None
        by_type, general = _reply_evidence(state, allowed)
        if generated_text_problem(reply, by_type, general):
            return None, "ungrounded_number", None
        return (strip_source_ids(reply, allowed), citations), "pass", None
