# Protocol: REST API Contract (Backend ↔ Frontend)

**Base URL:** `http://localhost:8000/api/v1` · **Auth:** `Authorization: Bearer <JWT>` · **Content-Type:** `application/json`
**Nguồn sự thật:** file này + `frontend/src/types/api.ts` (mirror). Backend `app/schemas/*` phải khớp. Swagger tự sinh tại `/docs`.
**Chủ sở hữu:** Backend. Frontend tiêu thụ. Muốn đổi → PR `contract/*`, tag cả team.

## Quy ước chung
- ID: UUID string. Ngày: ISO-8601 (`2026-09-14`, `2026-09-14T08:00:00Z`).
- Lỗi: `{ "detail": string }` (400 vi phạm nghiệp vụ/guardrail, 401 chưa đăng nhập/sai token tư vấn, 403 sai role hoặc không phải bác sĩ phụ trách, 404, 409 sai trạng thái, 502 lỗi AI — thông điệp cố định, không lộ lỗi nội bộ). Lỗi kiểm tra dữ liệu đầu vào do FastAPI trả `422 { "detail": [...] }`.
- Phân trang: `?page=1&page_size=20` (`page ≥ 1`, `1 ≤ page_size ≤ 100`) → `{ items, total, page, page_size }`.
- Kiểu AI (`NavigatorReply`, `ClinicalBrief`, `ScreeningPlan`, `QuestionAnswer`…) **giống hệt** `AI_CORE_CONTRACT.md`.

## Hành trình người dùng ↔ endpoint

| Giai đoạn | Người dùng | Endpoint |
|---|---|---|
| 1. Tìm hiểu (ẩn danh) | Người dân | `/navigator/*`, `/services`, `/education/*` |
| 2. Tạo tài khoản & đặt lịch | Bệnh nhân | `/auth/register` (kèm phiên tư vấn), `/appointments` |
| 3. Khám | Bác sĩ | `/doctor/appointments/*`, `/doctor/encounters/*`, `/doctor/patients/*` |
| 4. Theo dõi | Bệnh nhân | `/patients/me/record`, `/encounters/{id}`, `/reminders` |

## 1. Navigator — công khai, không cần đăng nhập

| Method | Path | Auth | Body | Response |
|---|---|---|---|---|
| GET | `/navigator/questionnaire` | — | — | `Questionnaire` (bảng hỏi nhanh) |
| GET | `/navigator/certainty-levels` | — | — | `CertaintyLevelsOut` (bảng chú thích mức độ chắc chắn 1–3) |
| POST | `/navigator/consultations` | tuỳ chọn Bearer (patient) | — | `201 ConsultationCreated` |
| GET | `/navigator/consultations/{id}` | `X-Consult-Token` hoặc Bearer chủ sở hữu | — | `ConsultationOut` |
| POST | `/navigator/consultations/{id}/messages` | `X-Consult-Token` hoặc Bearer chủ sở hữu | `NavigatorMessageIn` | `ConsultationOut` (`last_reply` là lượt mới nhất) |
| POST | `/navigator/consultations/{id}/claim` | Bearer patient + `X-Consult-Token` | — | `ConsultationOut` (gắn phiên vào tài khoản đã có) |
| GET | `/services` | — | — | `ServiceOut[]` (danh mục dịch vụ mô phỏng) |
| GET | `/education` | — | — | `{ cancer_type, title }[]` |
| GET | `/education/{cancer_type}` | — | — | `EducationContent` |

```
NavigatorMessageIn  = { message?: string (≤2000), answers?: Answer[], model_id?: string,
                        certainty_level?: 1..3 }   // ít nhất message hoặc answers; certainty_level mặc định 3
CertaintyLevelsOut  = { default_level: 3, min_level: int, guardrails: string[],
                        levels: { level, label, llm_receives: string[], protections: string[], guardrails: boolean }[] }
ConsultationCreated = { access_token: string, consultation: ConsultationOut }   // token chỉ trả một lần
ConsultationOut     = { id, linked:boolean, intake: IntakeProfile,
                        messages: {role,content,at,model?,latency_ms?,certainty_level?,
                                   documents?: {doc_id,title,section,url,review_status?,cited}[]|null}[],  // [] = không dùng tài liệu
                        last_reply: NavigatorReply|null,
                        turn_count:int, max_turns:int, history_window_turns:int, turn_limit_reached:boolean,
                        created_at, updated_at }
```

Quy tắc:
- Token tư vấn là chuỗi ngẫu nhiên; backend chỉ lưu SHA-256. Sai/thiếu token → 401. Phiên đã gắn tài khoản chỉ chủ sở hữu (Bearer) truy cập.
- `NavigatorReply.trace_events` luôn `[]` ở API công khai; trace đầy đủ lưu ở `agent_runs` (bác sĩ xem).
- `next_action`: `continue_chat` → tiếp tục hỏi; `suggest_booking` → FE hiển thị CTA "Đăng ký để đặt lịch" với `booking_hint.service_codes`; `urgent_care` → FE hiển thị cảnh báo đỏ + CTA đặt lịch ưu tiên + gọi 115 khi nặng.
- Red-flag đã ghi nhận trong phiên không bị gỡ ở các lượt sau (fail-safe) — ở mức độ chắc chắn 3.
- Mức độ chắc chắn (`certainty_level`, `ai_core/certainty.py`): 1 LLM thuần (chỉ system prompt) → 2 +tìm kết hợp BM25 + vector →
  3 đầy đủ: +luật tầm soát +guardrail (mặc định). Mức 1–2 **không có guardrail**: không chặn ngoài phạm vi/injection, red-flag
  không ngắt luồng, câu trả lời LLM nguyên văn, `suggestions = []`, `next_action = continue_chat`.
  Mức < `NAVIGATOR_MIN_CERTAINTY_LEVEL` (mặc định 1; triển khai thật đặt 3) → 400; ngoài 1..3 → 422. FE phải hiện cảnh báo khi
  mức < 3. `NavigatorReply.certainty_level` = mức đã dùng. Phiên lưu theo thang cũ 0–5 được quy đổi khi đọc: 0→1, 1–4→2, 5→3.
- Một phiên tối đa `NAVIGATOR_MAX_TURNS` lượt (mặc định 20; 1 lượt = 1 cặp hỏi–đáp, kể cả lượt gửi bảng hỏi). Đủ lượt →
  `turn_limit_reached = true`; POST message tiếp theo → `409` ("vui lòng bắt đầu cuộc hội thoại mới"). FE khoá ô nhập
  và mời tạo phiên mới (`POST /navigator/consultations`).
- Backend gửi cả lịch sử phiên cho AI Core; AI Core giữ nguyên văn `history_window_turns` lượt gần nhất
  (`NAVIGATOR_HISTORY_WINDOW_TURNS`, mặc định 8) và tóm tắt các lượt cũ hơn (FE hiển thị ghi chú khi
  `turn_count > history_window_turns`).
- `POST /navigator/consultations` giới hạn `CONSULT_CREATE_LIMIT` phiên / `CONSULT_CREATE_WINDOW_SECONDS` giây (mặc định 10 / 600) theo tài khoản nếu có Bearer, ngược lại theo IP kết nối; vượt → `429` + header `Retry-After` (giây). Bộ đếm nằm trong bộ nhớ tiến trình (một worker).

## 2. Auth

| Method | Path | Role | Body | Response |
|---|---|---|---|---|
| POST | `/auth/register` | public | `RegisterIn` | `201 UserOut`; role `doctor` → 403 |
| POST | `/auth/login` | public | `{ email, password }` | `{ access_token, token_type:"bearer", user: UserOut }`; sai → 401; sai quá `LOGIN_FAIL_LIMIT` lần / `LOGIN_FAIL_WINDOW_SECONDS` giây (mặc định 5 / 300) theo (IP, email) → `429` + `Retry-After` |
| GET | `/auth/me` | any | — | `UserOut` |

`RegisterIn = { email, password (≥6), full_name, role:"patient", consultation_id?, consultation_token? }`.
Khi có phiên tư vấn hợp lệ, chưa gắn: backend gắn phiên vào tài khoản, **điền sẵn hồ sơ** (tuổi, giới, tiền sử gia đình, hút thuốc, viêm gan) nếu đủ tuổi + giới, và ghi các mốc `account.created`, `consult.summary`, `red_flag.detected` vào hồ sơ xuyên suốt. Token sai → 400.

## 3. Bệnh nhân

| Method | Path | Body | Response |
|---|---|---|---|
| GET | `/patients/me/profile` | — | `PatientProfileOut` (404 nếu chưa có) |
| PUT | `/patients/me/profile` | `PatientProfileIn` | `PatientProfileOut` (ghi mốc `profile.updated`) |
| GET | `/patients/me/record` | — | `PatientRecordOut` (góc nhìn bệnh nhân) |
| POST | `/appointments` | `AppointmentIn` | `201 AppointmentOut` |
| GET | `/appointments` | — | `AppointmentOut[]` (của mình, mới nhất trước) |
| POST | `/appointments/{id}/cancel` | — | `AppointmentOut` (409 nếu đã completed/cancelled hoặc bác sĩ đã bắt đầu khám) |
| GET | `/encounters/{id}` | — | `EncounterOut` (góc nhìn bệnh nhân) |
| POST | `/encounters/{id}/questions` | `{ question (1–1000) }` | `QuestionAnswer` (409 nếu chưa finalized) |
| GET | `/reminders` | `?status=` | `ReminderOut[]` |
| POST | `/reminders/{id}/complete` | `{ completed_at?: date }` | `ReminderOut` |

Quy tắc đặt lịch:
- `service_code` phải có trong `/services`; `preferred_date` ≥ hôm nay; tối đa 3 lịch `requested|confirmed` đồng thời.
- `priority = urgent` khi `consultation_id` (của chính bệnh nhân) có red-flag hoặc dịch vụ là `oncology_priority`. Red-flag phát hiện **sau** khi đã đặt lịch → các lịch đang mở (`requested`/`confirmed`) của phiên đó được nâng lên `urgent` (mốc `appointment.escalated`, audit `appointment.escalate`).

**Quy tắc lộ dữ liệu (bắt buộc, có test):**
- Bệnh nhân **không bao giờ** thấy `brief`, `draft_plan`, `clinical_notes`, trace.
- `final_plan`, `conclusion`, `reminders` của encounter chỉ hiện khi `status=finalized`.
- Bệnh nhân chỉ xem dữ liệu của mình (khác chủ → 404).

## 4. Bác sĩ — Clinical Copilot & HITL

| Method | Path | Body | Response |
|---|---|---|---|
| GET | `/doctor/appointments` | `?status=&page=` | `Page<AppointmentOut>` (urgent trước, rồi theo ngày) |
| POST | `/doctor/appointments/{id}/confirm` | `{ scheduled_date }` | `AppointmentOut` (chỉ từ `requested`) |
| POST | `/doctor/appointments/{id}/start` | — | `EncounterOut` (tạo encounter + chạy Copilot brief; idempotent) |
| GET | `/doctor/patients` | `?q=` | `PatientListItem[]` |
| GET | `/doctor/patients/{id}/record` | — | `PatientRecordOut` (đầy đủ) |
| GET | `/doctor/encounters/{id}` | — | `EncounterOut` (đầy đủ) |
| POST | `/doctor/encounters/{id}/brief` | — | `EncounterOut` (sinh lại brief từ hồ sơ mới nhất; 409 nếu finalized; 403 nếu không phải bác sĩ đã bắt đầu khám) |
| POST | `/doctor/encounters/{id}/copilot` | `{ question, history: ChatTurn[] ≤8 }` | `QuestionAnswer` |
| POST | `/doctor/encounters/{id}/finalize` | `FinalizeEncounterIn` | `EncounterOut` (409 nếu đã finalized hoặc lịch hẹn không ở trạng thái `confirmed`; 403 nếu không phải bác sĩ đã bắt đầu khám) |
| GET | `/doctor/metrics` | — | `MetricsOut` |
| GET | `/doctor/agent-runs` | `?agent=&page=` | `Page<AgentRunOut>` |

`MetricsOut` (bổ sung 18/12/2026, tuỳ chọn với client cũ): `agent_outcomes: {outcome: count}`, `agent_issues: [{reason, count, stage, component}]` (xếp theo tần suất).
`AgentRunOut.diagnosis` = `{outcome, stage, reason, component, hint, bottleneck, bottleneck_share, warnings[], needs_attention}` — tính từ `events` bằng `ai_core.diagnostics.diagnose`. `outcome ∈ llm_ok | rules_ok | safe_stop | abstain | fallback | error`.
| GET | `/doctor/reminders/due` | — | `ReminderOut[]` |

`FinalizeEncounterIn = { conclusion (bắt buộc), clinical_notes?, final_plan?: ScreeningPlan|null, use_draft?: boolean, follow_up?: { date, note? (≤200) }|null }`

Quy tắc HITL:
- Không gửi `final_plan` và `use_draft != false` → dùng `draft_plan` của Copilot. `final_plan: null` hoặc `use_draft=false` mà không gửi plan → kết thúc khám không lập kế hoạch (vẫn bắt buộc `conclusion`).
- Plan gửi lên phải qua `validate_plan` (mỗi item có nguồn là tài liệu có trong kho guideline; không có ngôn ngữ chẩn đoán ở mọi trường văn bản) → vi phạm 400. `interval_months` tối đa 120 → vượt 422.
- Plan khác bản nháp (kể cả bỏ bản nháp) → audit `plan.edit` (before/after). Reminder chỉ sinh cho item có `next_due`.
- `follow_up` (29/12/2026, tuỳ chọn): lịch tái khám bác sĩ hẹn, độc lập với kế hoạch tầm soát; `date` ≥ hôm nay (sai → 422). Sinh một
  reminder `cancer_type = "other"`, `method = "Tái khám[: note]"`, không lặp chu kỳ; ghi vào mốc `encounter.finalized` và audit.
- V1: `brief.provenance` và `draft_plan.provenance` (`Provenance`, xem AI_CORE_CONTRACT). Khi finalize, `final_plan.provenance`
  được backend lấy từ bản nháp và đặt `approval_status` = `approved` (giữ nguyên nội dung) hoặc `edited`; provenance client gửi
  lên bị bỏ qua. Không có bản nháp → `provenance = null`. Bệnh nhân nhận `final_plan.provenance = null`.
- E4: mọi `Source` guideline (trong brief, kế hoạch, câu trả lời, nội dung giáo dục) có `review_status` = `draft` | `reviewed`
  (`null` với nguồn `record:`). Khi finalize, backend đặt lại `review_status` của từng nguồn trong `final_plan` theo kho
  guideline, không tin client; trường này không tính là bác sĩ sửa (`plan_edited`).
- H1: finalize lưu `approval_hash` = sha256(JSON chuẩn hoá {encounter_id, patient_id, doctor_id, final_plan (kèm provenance),
  conclusion, clinical_notes, finalized_at}) và ghi vào audit `encounter.finalize`. Mỗi lần đọc, `EncounterOut.integrity` =
  `ok` | `mismatch` (nội dung đã duyệt bị sửa ngoài luồng — log ERROR, cảnh báo critical trên metrics, UI cảnh báo cả bác sĩ
  lẫn bệnh nhân) | `none` (chưa kết thúc khám / encounter trước H1). Đây là **phát hiện** thay đổi, không phải chống giả mạo.
  `EncounterOut.review_seconds` (chỉ bác sĩ) = kết thúc khám − lúc brief (sinh lại) hiển thị.
- Finalize → appointment `completed`, mốc `encounter.finalized` (kèm `cancer_types`) vào hồ sơ; bệnh nhân thấy kết luận + kế hoạch.
  Bệnh nhân đọc lần khám hoặc hỏi về kế hoạch khi nội dung không khớp bản đã duyệt → `409` (không nhận nội dung bị sửa);
  bác sĩ vẫn đọc được với `integrity = "mismatch"`.

### Quan sát & kinh tế (O1, 12/2026 — chỉ thêm trường)
`MetricsOut` ngoài các chỉ số vận hành cũ có thêm:
- `llm_runs`, `llm_calls_per_request`, `tokens_per_request_p50/p95`, `usage_estimated_ratio` (tỉ lệ lượt mà token là ước lượng vì provider không trả `usage`).
- `cost_usd_total`, `cost_per_request` (trên mọi lượt `agent_runs`), `cost_per_successful_task` (lượt không bị guard chặn và không rơi về fallback vì lỗi LLM), `cost_per_patient_journey` (nhóm theo `patient_id`, chưa gắn tài khoản thì theo `consultation_id`).
- `cost_known_ratio`: tỉ lệ lượt gọi LLM đã biết giá. Model chưa có trong `ai_core/data/pricing.json` → chi phí **không** được đoán, lượt đó không cộng vào tổng. Model `:free`, Ollama, mock = 0.
- `llm_error_rate`, `llm_errors_by_reason` (`timeout|rate_limited|provider_down|model_missing|auth_error|schema_error|deadline|unknown`): fallback do provider, tách khỏi `agent_fallback_rate` (gồm cả guard chặn).
- `red_flag_semantic` (C-4): `off|not_loaded|on|unavailable`, trạng thái lớp red-flag ngữ nghĩa trong tiến trình backend.

`MetricsOut` (H1, chỉ đo — Q8): `review_seconds_p50`, `approved_unedited_rate` (duyệt nguyên bản nháp),
`fast_unedited_rate` (duyệt < 30 s và không sửa), `review_by_doctor: {doctor_id, finalized, unedited_rate, fast_unedited_rate,
review_seconds_p50}[]`, `approval_integrity_mismatches`.

`AgentRunOut` thêm (nullable — null = lượt không gọi LLM): `model` (`provider:model`), `prompt_version`, `llm_calls`, `input_tokens`, `output_tokens`, `usage_estimated`, `cost_usd`, `fallback_reason`.

## 5. Reminders
`ReminderOut = { id, encounter_id, patient_id, cancer_type, method, due_date, status, completed_at, message }`.
Scheduler chuyển `scheduled → due` khi tới hạn và sinh lời nhắc. Hoàn thành → tạo chu kỳ kế tiếp theo `interval_months` của kế hoạch đã duyệt (không tạo trùng); ghi mốc `reminder.done`.

## 6. Health
`GET /health` → `{ status:"ok", agent:"mock"|"real", db:"ok" }`

`GET /health/llm` (O3, công khai, **không bao giờ tự gọi model**) →
`{ status: "ok"|"degraded"|"down"|"mock"|"unknown", model, last_probe: {status, model, checked_at, error_kind, latency_ms}|null,
recent: {window_minutes, runs, llm_attempts, llm_errors, errors_by_reason, error_rate, baseline_error_rate}, alerts: AlertOut[],
safety: {red_flag_semantic: "off"|"not_loaded"|"on"|"unavailable"} }`. `safety` có cả ở chế độ mock; đọc trạng thái không tải model.
`POST /doctor/llm-probe` (bác sĩ) gọi model **một lần** (tốn 1 lượt quota), cache 1 giờ, trả cùng dạng. Backend cũng probe
một lần lúc khởi động (`LLM_PROBE_ON_STARTUP`).

`AlertOut = { code, severity: "warning"|"critical", message }` — cũng có trong `MetricsOut.alerts`. Mã:
`probe_<kind>` (probe thất bại; `model_missing`/`auth_error` = critical), `runs_<kind>` (lượt gần đây rơi về câu mẫu vì
model bị gỡ/sai khoá — critical), `llm_error_rate_high` (tỉ lệ lỗi LLM > 20% trong 60 phút, ≥ 5 lượt), `llm_error_rate_spike`
(≥ 2× mức 24 giờ trước), `red_flag_semantic_unavailable` (warning — bật nhưng không nạp được model embedding, red-flag chỉ
còn luật). Scheduler kiểm 5 phút/lần, cảnh báo mới → log `llm_alert` và webhook nếu đặt `ALERT_WEBHOOK_URL`
(payload chỉ có code/severity/message).

## Ví dụ luồng FE
```
(ẩn danh) POST /navigator/consultations → lưu {id, access_token} ở localStorage
          POST /navigator/consultations/{id}/messages {message | answers}  (lặp)
            └ next_action = suggest_booking | urgent_care → CTA → /register?consult=<id>
POST /auth/register {…, consultation_id, consultation_token} → login → POST /appointments {service_code, preferred_date, consultation_id}
doctor: GET /doctor/appointments → confirm → start (brief) → copilot → finalize
patient: GET /patients/me/record → GET /encounters/{id} (finalized) → POST /encounters/{id}/questions
```
