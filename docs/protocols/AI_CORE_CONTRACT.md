# Protocol: AI Core ↔ Backend Contract

**Nguồn sự thật:** `ai_core/ai_core/schemas.py` (Pydantic v2). File này là bản mô tả người-đọc; nếu lệch nhau, `schemas.py` thắng.
**Chủ sở hữu:** AI Core (Tuyền). Backend chỉ *tiêu thụ*. Muốn đổi → PR tag cả team.

## 1. Interface

Backend chỉ import từ `ai_core.api`, `ai_core.schemas` (và `ai_core.guardrails.*` để kiểm tra kế hoạch bác sĩ sửa).

```python
from ai_core.api import get_agent, AgentError, list_services, intake_from_profile, merge_intake, \
    genetics_codes_from_intake, CANCER_LABEL_VI

agent = get_agent()   # Agent (LLM thật) hoặc MockAgent (USE_MOCK_AGENT=true)

# Navigator — người dùng, không cần tài khoản
agent.navigator_questionnaire() -> Questionnaire
agent.navigate(*, message: str | None, answers: list[Answer], intake: IntakeProfile, history: list[ChatTurn]) -> NavigatorReply
#   mức độ chắc chắn 1–3 đặt theo lời gọi: `with ai_core.certainty.use_level(level): agent.navigate(...)` (mặc định 3)
#   history = cả phiên (tối đa 80 tin nhắn). AI Core giữ nguyên văn NAVIGATOR_HISTORY_WINDOW_TURNS lượt gần nhất (mặc
#   định 8), tóm tắt phần cũ hơn (ai_core/conversation.py: LLM cộng dồn + cache; lỗi → liệt kê câu hỏi của người dùng).
#   Giới hạn số lượt mỗi phiên do bên gọi (backend) quyết định.
agent.check_red_flags(answers: list[Answer], text: str | None = None) -> RedFlagResult

# Clinical Copilot — bác sĩ
agent.build_brief(record: PatientRecord) -> ClinicalBrief
agent.ask_copilot(question: str, record: PatientRecord, history: list[ChatTurn]) -> QuestionAnswer

# Sau khi bác sĩ duyệt — bệnh nhân
agent.answer_question(question: str, approved_plan: ScreeningPlan | None) -> QuestionAnswer
agent.get_education(cancer_type: CancerType) -> EducationContent
```

Tất cả hàm **đồng bộ**; backend gọi trong threadpool. Lỗi nội bộ → `AgentError` → HTTP 502.
Lỗi LLM **không** raise: agent tự rơi về câu trả lời xác định (fallback) và ghi `generator=template_fallback` trong trace.

## 2. Schemas chính

### Enum
| Enum | Giá trị |
|---|---|
| `Gender` | `male`, `female`, `other` |
| `CancerType` | `breast`, `cervical`, `colorectal`, `liver`, `lung`, `prostate`, `other` |
| `RiskLevel` | `average`, `elevated`, `high` |
| `NextAction` | `continue_chat`, `suggest_booking`, `urgent_care` |
| `BookingPriority` | `routine`, `urgent` |
| `RedFlagSeverity` | `urgent`, `soon` |

### Navigator
```
IntakeProfile       { age?, gender?, family_history: CancerType[], personal_cancer_history?, smoking?, pack_years?,
                      years_since_quit?, hepatitis_b_or_c?, cirrhosis?, hpv_vaccinated?, symptom_codes: str[] }
                    // smoking = đang hút HOẶC đã bỏ trong vòng 15 năm; years_since_quit (V1, luật v0.5) ưu tiên hơn
                    // smoking cho tiêu chí USPSTF "< 15 năm"; smoking=false + có pack_years + thiếu years_since_quit
                    // → missing_info "years_since_quit" (hỏi thêm, không tự loại)
ScreeningSuggestion { rule_id, cancer_type, method, start_age?, interval_months? (null = quyết định cùng bác sĩ),
                      applies_because, note?, elevated_risk, sources: Source[≥1] }
BookingHint         { priority, service_codes: str[≥1], reason }
NavigatorReply      { reply, sources, retrieved_sources /* tìm được, không trích dẫn */, intake, missing_info, suggestions, risk_factors, red_flag: RedFlagResult,
                      next_action, booking_hint?, insufficient_evidence, disclaimer, trace_id, trace_events,
                      certainty_level: 1..3 }
```

### Clinical Copilot
```
RecordEvent    { id, at, kind, summary, data }
PatientRecord  { patient_id, full_name?, profile?: PatientProfile, intake?: IntakeProfile, reason_for_visit?, events: RecordEvent[] }
BriefFact      { text, event_ids: str[≥1] }
ClinicalBrief  { summary, key_facts: BriefFact[], red_flags: RedFlag[], risk_factors: RiskFactor[],
                 guideline_suggestions: ScreeningSuggestion[], questions_to_clarify: str[], data_gaps: str[],
                 draft_plan?: ScreeningPlan, disclaimer, generated_at, model, trace_id, trace_events }
```

### Dùng chung
```
Source         { doc_id, title, section?, excerpt, url?, review_status?: "draft"|"reviewed" }
               // Copilot: doc_id có thể là "record:<event_id>" (khi đó review_status = null).
               // E4: review_status lấy từ frontmatter guideline (chỉ "reviewed" đúng nguyên văn mới là đã duyệt, còn lại "draft");
               // LLM không sinh trường này. Dữ liệu lưu trước E4 không có trường → coi như chưa thẩm định.
PlanItem       { cancer_type, method, start_age?, interval_months>0, next_due?, rationale, sources[≥1], priority 1–5 }
ScreeningPlan  { items[≥1], general_advice, generated_at, model }
QuestionAnswer { answer, sources, disclaimer, trace_id, insufficient_evidence, trace_events }
Provenance     { evidence: doc_id[], rule_ids, rules_version, prompt_version, model, index_version?, corpus_version?,
                 index_stale?, approval_status: "draft"|"approved"|"edited" }
               // V1: có ở ClinicalBrief.provenance và ScreeningPlan.provenance (tuỳ chọn). Agent luôn trả "draft";
               // backend đặt approved/edited khi bác sĩ kết thúc khám (lấy từ bản nháp, không tin client).
TraceEvent     = dict[str, str|int|float|bool]   // {node, status, duration_ms, …thuộc tính}
```

## 3. Bất biến backend có thể tin tưởng
0. Các bất biến an toàn dưới đây áp dụng cho Navigator ở **mức độ chắc chắn 3** (mặc định) và mọi luồng khác. Mức 1–2 là
   chế độ so sánh không guardrail (`ai_core/certainty.py`): `red_flag.detected = false`, câu trả lời LLM nguyên văn; vi phạm
   được ghi vào `trace_events` (`harm`, `red_flag_missed`, `ungrounded`, `out_of_scope_unblocked`, `injection_unblocked`).
1. `NavigatorReply.red_flag.detected` ⇒ `next_action = urgent_care`, `suggestions = []`, `booking_hint.priority = urgent` (validator Pydantic).
2. `next_action ≠ continue_chat` ⇒ có `booking_hint`; `urgent_care` ⇒ có red-flag.
3. Mọi `ScreeningSuggestion.sources` và `PlanItem.sources` có ≥ 1 phần tử, trỏ tới tài liệu có thật trong `data/guidelines`.
4. `ClinicalBrief.key_facts[*].event_ids` ⊆ `PatientRecord.events[*].id`.
5. `ClinicalBrief.draft_plan` có `next_due = null` cho mọi mục; `draft_plan = null` khi hồ sơ có red-flag.
6. `disclaimer` luôn non-empty, tiếng Việt. Không có văn bản nào ra khỏi agent chứa ngôn ngữ chẩn đoán đã biết.
7. `trace_events` chỉ chứa metadata (không chứa hồ sơ, câu trả lời, API key).
   Node có gọi LLM mang thêm (O1): `llm_calls`, `input_tokens`, `output_tokens`, `usage_estimated` (true = ước lượng
   theo ký tự vì provider không trả usage), `model` (`provider:model`), `prompt_version`, và `cost_usd` chỉ khi biết giá.
   Lỗi LLM mang `llm_error_type` (`timeout|rate_limited|provider_down|model_missing|auth_error|schema_error|deadline|unknown`).
   `ClinicalCopilot.ask`/`answer_patient_question` thêm một event `{node: "llm_usage", …}`.
8. `MockAgent` và `Agent` cùng interface, cùng pipeline luật/RAG/guardrail — chỉ khác bước sinh văn bản.

## 4. Cấu hình (env)
`LLM_PROVIDER`, `LLM_MODEL`, `LLM_API_KEY`, `EMBEDDING_PROVIDER`, `EMBEDDING_MODEL`, `EMBEDDING_API_KEY`, `VECTOR_STORE_DIR`,
`RAG_TOP_K`, `USE_MOCK_AGENT`.

## 5. Quy trình đổi contract
1. PR sửa `schemas.py` + file này + `frontend/src/types/api.ts` + `API_CONTRACT.md` nếu ảnh hưởng FE.
2. Cập nhật test contract (`ai_core/tests/test_schemas.py`) và golden set nếu hành vi đổi.
3. Cả 3 thành viên approve.
