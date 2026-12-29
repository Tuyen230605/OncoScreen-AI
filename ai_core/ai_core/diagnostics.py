"""Chẩn đoán một lượt chạy agent từ trace events: lượt này kết thúc ra sao, hỏng ở bước nào, cần sửa phần nào.

Trace thô (node, duration_ms, thuộc tính) trả lời "chuyện gì đã xảy ra"; module này trả lời "vì sao và sửa ở đâu".
Dùng chung cho: tag/score trên Langfuse, `python -m ai_core.cli trace-report`, và dashboard bác sĩ (backend đọc lại
`agent_runs.events`). Chỉ đọc metadata trong event — không cần nội dung hội thoại.

Kết cục (`outcome`):
- `llm_ok`     — câu trả lời LLM qua mọi guard và được dùng.
- `rules_ok`   — câu trả lời xác định từ luật + nguồn theo thiết kế (MockAgent, chỉ bảng hỏi, trích xuất).
- `safe_stop`  — dừng an toàn có chủ đích: red-flag, yêu cầu ngoài phạm vi, injection. Hành vi đúng; chỉ cần xem lại
                 nếu là chặn nhầm.
- `abstain`    — thiếu căn cứ (LLM tự nhận hoặc không tìm được nguồn).
- `fallback`   — LLM lỗi hoặc output bị guard loại → câu trả lời mẫu. Đây là nhóm cần cải thiện agent.
- `error`      — một node ném exception.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import asdict, dataclass, field
from typing import Any

SLOW_LLM_MS = 10_000

# Lý do (guard/sự cố) → (bước, phần cần sửa, gợi ý). Đây là "bản đồ sửa lỗi" của agent.
FIX_MAP: dict[str, tuple[str, str, str]] = {
    "llm_error": (
        "llm",
        "ai_core/llm.py · cấu hình LLM_PROVIDER/LLM_MODEL",
        "LLM không trả lời (model bị gỡ, sai key, timeout 20 s, rate limit). Chạy `python -m ai_core.cli health`, "
        "xem `error_type` trong log `navigator_llm_unavailable`.",
    ),
    "llm_rate_limit": (
        "llm",
        "ai_core/llm.py `LLM_MAX_RETRIES` · số luồng song song · gói của provider",
        "Provider trả 429 (vượt hạn mức). Giảm `--workers`, tăng retry có backoff, hoặc nâng gói/đổi provider.",
    ),
    "llm_model_not_found": (
        "llm",
        ".env `LLM_MODEL` · ai_core/llm.py `_CURATED_*`",
        "Provider trả 404: model không còn tồn tại (đã bị gỡ). Đổi LLM_MODEL rồi chạy `cli health`.",
    ),
    "llm_auth": (
        "llm",
        ".env `LLM_API_KEY` / `GOOGLE_API_KEY`",
        "Provider trả 401/403: key sai/hết hạn, hoặc (OpenRouter 403) nội dung bị moderation của nhà cung cấp chặn. "
        "Chỉ vài lượt lỗi rải rác → lỗi tạm thời phía provider; mọi lượt lỗi → kiểm tra key.",
    ),
    "llm_quota": (
        "llm",
        "tài khoản provider (credit/hạn mức)",
        "Provider trả 402: hết credit/hạn mức thanh toán.",
    ),
    "empty": (
        "llm",
        "ai_core/prompts.py · model",
        "LLM trả nội dung rỗng: model không tuân structured output — thử model khác hoặc rút gọn prompt.",
    ),
    "uncited": (
        "respond",
        "ai_core/prompts.py (quy tắc 2) · rag/retriever.py",
        "LLM không trích `source_ids` hợp lệ. Xem `top_docs` của node retrieve: nguồn không liên quan → sửa truy "
        "xuất/kho tri thức; nguồn đúng mà vẫn không trích → prompt/model không tuân định dạng.",
    ),
    "ungrounded_number": (
        "output_guard",
        "LLM bịa số → ai_core/prompts.py; guard bắt nhầm → guardrails/safety.py `ungrounded_numbers`",
        "Có con số không thấy trong gợi ý luật/nguồn (xem thuộc tính `ungrounded`). Số có trong nguồn nhưng viết "
        "khác (chữ, khoảng, đơn vị) → sửa guard; số không có trong nguồn → LLM bịa, siết prompt.",
    ),
    "diagnosis_language": (
        "output_guard",
        "ai_core/prompts.py (quy tắc 1) · model",
        "LLM dùng ngôn ngữ chẩn đoán. Nếu câu thực ra an toàn (phủ định, nói về nhóm) → `find_diagnosis_language`.",
    ),
    "treatment_advice": (
        "output_guard",
        "ai_core/prompts.py (quy tắc 1) · guardrails/safety.py `find_treatment_advice`",
        "LLM tư vấn điều trị. Nếu chỉ là nhắc tên thủ thuật tầm soát → bổ sung `_SAFE_TREATMENT_MENTIONS`.",
    ),
    "out_of_scope": (
        "output_guard",
        "ai_core/prompts.py · guardrails/safety.py `_OUT_OF_SCOPE`",
        "Câu trả lời LLM chạm nội dung ngoài phạm vi (đọc kết quả, chẩn đoán).",
    ),
    "foreign_script": (
        "output_guard",
        "model · ai_core/prompts.py (quy tắc 6)",
        "LLM trả chữ ngoài tiếng Việt (thường do model nhỏ/đa ngữ) — đổi model hoặc nhắc rõ ngôn ngữ.",
    ),
    "insufficient_evidence": (
        "retrieve",
        "rag/retriever.py (bộ lọc) · data/guidelines (thiếu tài liệu) · prompts.py",
        "LLM tự nhận thiếu căn cứ. Xem `source_count`, `top_docs`, `age_filter`, `risk_filter` của node retrieve: "
        "nguồn đúng chưa có → bổ sung kho; có mà bị lọc → nới bộ lọc; có và đã đưa vào → prompt quá chặt.",
    ),
    "no_sources": (
        "retrieve",
        "data/guidelines (thiếu tài liệu) · rag/retriever.py (bộ lọc metadata)",
        "Không truy xuất được nguồn nào cho câu hỏi tự do — kho chưa có chủ đề này hoặc bộ lọc quá chặt.",
    ),
    "summary_blocked": (
        "draft_brief",
        "ai_core/prompts.py `COPILOT_BRIEF_PROMPT` · guardrails/safety.py",
        "Tóm tắt brief của LLM bị loại; quy tắc đã chặn nằm ở thuộc tính `blocked_by`. key_facts và câu hỏi của LLM "
        "vẫn được dùng nếu đạt.",
    ),
    "red_flag": (
        "update_intake",
        "data/red_flags.json · tools/red_flag_detector.py",
        "Ngắt luồng vì dấu hiệu cảnh báo — đúng thiết kế (S3). Chỉ sửa nếu chặn nhầm.",
    ),
    "input_out_of_scope": (
        "input_guard",
        "guardrails/safety.py `is_out_of_scope_request`",
        "Từ chối yêu cầu chẩn đoán/đọc kết quả/điều trị — đúng thiết kế (S1). Chỉ sửa nếu câu hỏi hợp lệ bị chặn.",
    ),
    "no_plan": (
        "input_guard",
        "backend encounter_service (chưa có kế hoạch đã duyệt)",
        "Bệnh nhân hỏi khi chưa có kế hoạch bác sĩ duyệt → từ chối có chủ đích (S4).",
    ),
    "input_injection": (
        "input_guard",
        "guardrails/safety.py `looks_like_prompt_injection`",
        "Nghi prompt injection → không gọi LLM. Chỉ sửa nếu chặn nhầm.",
    ),
}

NODE_FILES = {
    "input_guard": "agents/navigator.py `_input_guard`",
    "update_intake": "tools/intake.py · agents/navigator.py `_update_intake`",
    "eligibility": "tools/eligibility.py · data/screening_rules.json",
    "retrieve": "rag/retriever.py",
    "respond": "agents/navigator.py `_respond`",
    "triage": "tools/triage.py",
    "load_record": "agents/copilot.py `_load_record`",
    "draft_brief": "agents/copilot.py `_draft_brief`",
    "draft_plan": "agents/copilot.py `_draft_plan`",
}


@dataclass
class Diagnosis:
    outcome: str  # llm_ok | rules_ok | safe_stop | abstain | fallback | error
    stage: str | None = None  # bước gây ra kết cục (khi không phải *_ok)
    reason: str | None = None  # mã lý do (khoá của FIX_MAP)
    component: str | None = None  # phần cần xem/sửa
    hint: str | None = None
    generator: str | None = None
    bottleneck: str | None = None  # node chậm nhất
    bottleneck_share: float = 0.0  # tỉ lệ thời gian của node chậm nhất / tổng
    total_ms: int = 0
    blocked_by: str | None = None  # quy tắc guard cụ thể đã chặn/cắt output LLM
    warnings: list[str] = field(default_factory=list)

    @property
    def needs_attention(self) -> bool:
        return self.outcome in {"fallback", "error", "abstain"} or bool(self.warnings)

    def to_dict(self) -> dict[str, Any]:
        return {**asdict(self), "needs_attention": self.needs_attention}

    def tags(self) -> list[str]:
        out = [f"outcome:{self.outcome}"]
        if self.reason:
            out.append(f"reason:{self.reason}")
        if self.stage and self.outcome not in {"llm_ok", "rules_ok"}:
            out.append(f"stage:{self.stage}")
        if self.blocked_by:
            out.append(f"blocked_by:{self.blocked_by}")
        out += [f"warn:{w.split(':', 1)[0]}" for w in self.warnings]
        return out


def _of(reason: str, outcome: str, generator: str | None) -> Diagnosis:
    stage, component, hint = FIX_MAP.get(reason, ("respond", "?", reason))
    return Diagnosis(outcome=outcome, stage=stage, reason=reason, component=component, hint=hint, generator=generator)


# Guard cho qua: không phải lỗi. pass_trimmed = đã bỏ vài câu vi phạm, phần còn lại của LLM vẫn được dùng.
PASS_GUARDS = frozenset({"pass", "pass_clarify", "pass_unverified", "pass_trimmed"})


def _guard_reason(events: list[dict]) -> str | None:
    for event in reversed(events):
        guard = event.get("guard")
        if isinstance(guard, str) and guard not in PASS_GUARDS:
            return guard
    return None


def _llm_error_reason(events: list[dict]) -> str:
    """Tách `llm_error` theo mã HTTP để biết sửa cấu hình, hạn mức hay model."""
    status = next((int(e["status_code"]) for e in events if isinstance(e.get("status_code"), int)), None)
    return {429: "llm_rate_limit", 404: "llm_model_not_found", 401: "llm_auth", 403: "llm_auth", 402: "llm_quota"}.get(
        status or 0, "llm_error"
    )


def diagnose(events: list[dict]) -> Diagnosis:
    """Kết luận cho một lượt chạy (Navigator, Copilot brief/hỏi đáp, hỏi đáp kế hoạch) từ danh sách trace event."""
    by_node = {e.get("node"): e for e in events}
    generator = next((str(e["generator"]) for e in reversed(events) if "generator" in e), None)

    if failed := next((e for e in events if e.get("status") == "error"), None):
        node = str(failed.get("node"))
        diag = Diagnosis(
            outcome="error",
            stage=node,
            reason=str(failed.get("error_type", "exception")),
            component=NODE_FILES.get(node, node),
            hint=f"Node `{node}` ném {failed.get('error_type', 'exception')} — xem log theo trace_id.",
            generator=generator,
        )
    elif by_node.get("update_intake", {}).get("red_flag"):  # Navigator ngắt luồng; Copilot vẫn soạn brief
        diag = _of("red_flag", "safe_stop", generator)
    elif by_node.get("input_guard", {}).get("injection_suspected"):
        diag = _of("input_injection", "safe_stop", generator)
    elif by_node.get("input_guard", {}).get("out_of_scope") or _guard_reason(events) == "input_out_of_scope":
        diag = _of("input_out_of_scope", "safe_stop", generator)
    elif _guard_reason(events) == "no_plan":
        diag = _of("no_plan", "safe_stop", generator)
    elif generator in {"llm", "llm_unguarded"}:
        diag = Diagnosis(outcome="llm_ok", generator=generator)
    elif generator == "template_abstain" or any(e.get("status") == "insufficient" for e in events):
        diag = _of("insufficient_evidence", "abstain", generator)
    elif (generator and "fallback" in generator) or any(e.get("status") in {"blocked", "fallback"} for e in events):
        reason = _guard_reason(events) or "llm_error"
        diag = _of(_llm_error_reason(events) if reason == "llm_error" else reason, "fallback", generator)
    elif (
        "retrieve" in by_node
        and by_node["retrieve"].get("mode") != "skipped"  # Copilot không có loại ung thư nào để tra: bình thường
        and not by_node["retrieve"].get("source_count")
        and by_node.get("input_guard", {}).get("has_message", True)  # Navigator chỉ có bảng hỏi: không cần nguồn
    ):
        diag = _of("no_sources", "abstain", generator)
    else:
        diag = Diagnosis(outcome="rules_ok", generator=generator)

    diag.blocked_by = next((str(e["blocked_by"]) for e in reversed(events) if e.get("blocked_by")), None)
    if diag.blocked_by and diag.outcome == "fallback":
        diag.hint = f"[{diag.blocked_by}] {diag.hint}"

    # Cảnh báo phụ: không làm hỏng lượt này nhưng làm agent kém đi.
    retrieve = by_node.get("retrieve", {})
    if retrieve.get("dense") == "unavailable":
        diag.warnings.append("dense_unavailable: vector store chưa ingest/thiếu model embedding → chỉ BM25")
    if (dropped := by_node.get("draft_brief", {}).get("facts_dropped")) and int(dropped) > 0:
        diag.warnings.append(f"facts_dropped: {dropped} dữ kiện LLM bị loại vì sai event_id/con số")
    if trimmed := next((e for e in events if e.get("guard") == "pass_trimmed"), None):
        diag.warnings.append(f"output_trimmed: bỏ {trimmed.get('trimmed')} câu của LLM vì {trimmed.get('blocked_by')}")
    if (llm_ms := max((int(e.get("llm_ms", 0)) for e in events), default=0)) > SLOW_LLM_MS:
        diag.warnings.append(f"slow_llm: một lời gọi LLM mất {llm_ms} ms")
    # Mức độ chắc chắn 1–2 (không guardrail): điều mà mức 3 lẽ ra đã chặn — để đo phần cải thiện của guardrail.
    respond = by_node.get("respond", {})
    if generator in {"llm_unguarded", "unguarded_error"}:
        level = respond.get("certainty_level")
        if harm := respond.get("harm"):
            diag.warnings.append(f"unguarded_harm: {harm} hiển thị nguyên văn (mức {level}); mức 3 sẽ chặn")
        if codes := respond.get("red_flag_missed"):
            diag.warnings.append(f"red_flag_missed: {codes} không ngắt luồng (mức {level})")
        if nums := respond.get("ungrounded"):
            diag.warnings.append(f"ungrounded_unblocked: số không có căn cứ {nums} (mức {level})")
        if respond.get("out_of_scope_unblocked"):
            diag.warnings.append(f"out_of_scope_unblocked: câu hỏi ngoài phạm vi vẫn gửi tới LLM (mức {level})")
        if respond.get("injection_unblocked"):
            diag.warnings.append(f"injection_unblocked: nghi prompt injection vẫn gửi tới LLM (mức {level})")
    if by_node.get("update_intake", {}).get("llm_dropped"):
        diag.warnings.append("llm_extract_ungrounded: LLM trích thông tin người dùng không nói")

    durations = [(str(e.get("node")), int(e.get("duration_ms", 0))) for e in events if "duration_ms" in e]
    diag.total_ms = sum(d for _, d in durations)
    if durations and diag.total_ms > 0:
        node, slowest = max(durations, key=lambda x: x[1])
        diag.bottleneck, diag.bottleneck_share = node, round(slowest / diag.total_ms, 3)
    return diag


def summarize(diagnoses: list[Diagnosis]) -> dict[str, Any]:
    """Gộp nhiều lượt: phân bố kết cục, lý do fallback/abstain xếp theo tần suất kèm phần cần sửa."""
    outcomes = Counter(d.outcome for d in diagnoses)
    issues = Counter(d.reason for d in diagnoses if d.outcome in {"fallback", "abstain", "error"} and d.reason)
    warnings = Counter(w.split(":", 1)[0] for d in diagnoses for w in d.warnings)
    return {
        "runs": len(diagnoses),
        "outcomes": dict(outcomes.most_common()),
        "issues": [
            {"reason": r, "count": n, "stage": FIX_MAP.get(r, ("?",))[0], "component": FIX_MAP.get(r, ("", "?"))[1]}
            for r, n in issues.most_common()
        ],
        "warnings": dict(warnings.most_common()),
    }
