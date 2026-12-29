/**
 * ★ CONTRACT — mirror của docs/protocols/API_CONTRACT.md và ai_core/ai_core/schemas.py.
 * KHÔNG tự thêm/sửa trường. Muốn đổi → PR `contract/*`.
 *
 * Hành trình: Navigator (ẩn danh) → tạo tài khoản & đặt lịch → bác sĩ khám với Clinical Copilot → theo dõi.
 */

// ---------- enums
export type Role = "patient" | "doctor";
export type Gender = "male" | "female" | "other";
export type CancerType = "breast" | "cervical" | "colorectal" | "liver" | "lung" | "prostate" | "other";
export type RiskLevel = "average" | "elevated" | "high";
export type QuestionType = "single_choice" | "multi_choice" | "number" | "boolean" | "text";
export type RedFlagSeverity = "urgent" | "soon";
export type NextAction = "continue_chat" | "suggest_booking" | "urgent_care";
export type BookingPriority = "routine" | "urgent";
export type AppointmentStatus = "requested" | "confirmed" | "completed" | "cancelled";
export type EncounterStatus = "in_progress" | "finalized";
export type ReminderStatus = "scheduled" | "due" | "done" | "skipped";
export type AgentName = "navigator" | "copilot" | "copilot_qa" | "patient_qa";
export type TraceEvent = Record<string, string | number | boolean>;

// ---------- auth
export interface UserOut {
  id: string;
  email: string;
  full_name: string;
  role: Role;
  created_at: string;
}
export interface RegisterIn {
  email: string;
  password: string;
  full_name: string;
  role: "patient";
  /** Gắn phiên tư vấn ẩn danh vào tài khoản mới (hồ sơ được điền sẵn từ thông tin đã cung cấp). */
  consultation_id?: string;
  consultation_token?: string;
}
export interface LoginIn {
  email: string;
  password: string;
}
export interface TokenOut {
  access_token: string;
  token_type: "bearer";
  user: UserOut;
}

// ---------- patient profile
export interface Lifestyle {
  smoking?: boolean;
  pack_years?: number;
  years_since_quit?: number; // V1: số năm đã bỏ thuốc (USPSTF: < 15 vẫn đủ điều kiện CT phổi)
  hepatitis_b_or_c?: boolean;
  cirrhosis?: boolean;
  alcohol?: "none" | "light" | "heavy";
  height_cm?: number;
  weight_kg?: number;
  bmi?: number;
  exercise?: "none" | "light" | "regular";
  [k: string]: unknown;
}
export interface PatientProfileIn {
  age: number;
  gender: Gender;
  genetics_history: string[]; // mã dạng "<cancer_type>_cancer_<người thân>", vd. "breast_cancer_mother"
  lifestyle: Lifestyle;
}
export interface PatientProfileOut extends PatientProfileIn {
  user_id: string;
  lifestyle_score: number | null;
  updated_at: string;
}

// ---------- questionnaire
export interface Question {
  id: string;
  text: string;
  type: QuestionType;
  options: string[] | null;
  required: boolean;
  depends_on: string | null; // "question_id=value"
}
export interface Questionnaire {
  version: string;
  questions: Question[];
}
export interface Answer {
  question_id: string;
  value: unknown;
}

// ---------- AI shared
export type SourceReviewStatus = "draft" | "reviewed";
export interface Source {
  doc_id: string; // guideline doc_id hoặc "record:<event_id>" (Copilot)
  title: string;
  section: string | null;
  excerpt: string;
  url: string | null;
  /** E4: trạng thái bác sĩ duyệt của guideline (lấy từ kho); null với nguồn hồ sơ; thiếu ở dữ liệu lưu trước E4. */
  review_status?: SourceReviewStatus | null;
}
export interface RedFlag {
  code: string;
  symptom: string;
  severity: RedFlagSeverity;
  advice: string;
}
export interface RedFlagResult {
  detected: boolean;
  flags: RedFlag[];
  message: string | null;
}
export interface RiskFactor {
  cancer_type: CancerType;
  level: RiskLevel;
  reasons: string[];
}
export interface ScreeningSuggestion {
  rule_id: string;
  cancer_type: CancerType;
  method: string;
  start_age: number | null;
  interval_months: number | null; // null = guideline không quy định chu kỳ (quyết định cùng bác sĩ)
  applies_because: string;
  note: string | null;
  elevated_risk: boolean;
  sources: Source[];
}
export interface PlanItem {
  cancer_type: CancerType;
  method: string;
  start_age: number | null;
  interval_months: number;
  next_due: string | null; // YYYY-MM-DD; bác sĩ điền khi duyệt → sinh nhắc lịch
  rationale: string;
  sources: Source[];
  priority: number;
}
/** V1 — kết quả dựa trên gì. `approval_status` do backend đặt khi bác sĩ kết thúc khám. Bệnh nhân không thấy. */
export interface Provenance {
  evidence: string[]; // doc_id guideline đã dùng
  rule_ids: string[];
  rules_version: string;
  prompt_version: string;
  model: string;
  index_version: string | null;
  corpus_version: string | null;
  index_stale: boolean | null;
  approval_status: "draft" | "approved" | "edited";
}
export interface ScreeningPlan {
  items: PlanItem[];
  general_advice: string;
  generated_at: string;
  model: string;
  provenance?: Provenance | null;
}
export interface EducationContent {
  cancer_type: CancerType;
  title: string;
  warning_signs: string[];
  prevention_tips: string[];
  body_md: string;
  sources: Source[];
}
export interface QuestionAnswer {
  answer: string;
  sources: Source[];
  disclaimer: string;
  trace_id: string;
  insufficient_evidence: boolean;
  trace_events: TraceEvent[];
}
export interface ChatTurn {
  role: "user" | "assistant";
  content: string;
}

// ---------- Navigator (public)
export interface IntakeProfile {
  age: number | null;
  gender: Gender | null;
  family_history: CancerType[];
  personal_cancer_history: boolean | null;
  smoking: boolean | null; // đang hút HOẶC đã bỏ trong vòng 15 năm
  pack_years: number | null;
  years_since_quit?: number | null; // V1 (đặc tả luật v0.5)
  hepatitis_b_or_c: boolean | null;
  cirrhosis: boolean | null;
  hpv_vaccinated: boolean | null;
  symptom_codes: string[];
}
export interface BookingHint {
  priority: BookingPriority;
  service_codes: string[];
  reason: string;
}
export interface NavigatorReply {
  reply: string;
  sources: Source[];
  retrieved_sources?: Source[]; // tìm được nhưng không trích dẫn; thiếu ở phiên cũ
  intake: IntakeProfile;
  missing_info: string[]; // "age" | "gender" | "pack_years" | "years_since_quit"
  suggestions: ScreeningSuggestion[];
  risk_factors: RiskFactor[];
  red_flag: RedFlagResult;
  next_action: NextAction;
  booking_hint: BookingHint | null;
  insufficient_evidence: boolean;
  disclaimer: string;
  trace_id: string;
  trace_events: TraceEvent[]; // luôn [] ở API công khai
  certainty_level: number; // 1–3; < 3 = không guardrail (chế độ so sánh)
}
/** Tài liệu gắn với một câu trả lời (bản gọn, không trích đoạn). */
export interface MessageDocument {
  doc_id: string;
  title: string;
  section: string | null;
  url: string | null;
  review_status?: SourceReviewStatus | null;
  cited: boolean; // false: tìm được nhưng câu trả lời không trích dẫn
}
export interface ConsultMessage {
  role: "user" | "assistant";
  content: string;
  at: string;
  model?: string | null;
  latency_ms?: number | null;
  certainty_level?: number | null;
  documents?: MessageDocument[] | null; // null/thiếu: tin nhắn cũ; []: không dùng tài liệu
}
export interface ModelOption {
  id: string;
  provider: string;
  model: string;
  label: string;
}
export interface AvailableModelsOut {
  default_id: string;
  models: ModelOption[];
}
export interface ConsultationOut {
  id: string;
  linked: boolean; // đã gắn vào tài khoản bệnh nhân
  intake: IntakeProfile;
  messages: ConsultMessage[];
  last_reply: NavigatorReply | null;
  turn_count: number; // số lượt (cặp hỏi–đáp) đã dùng
  max_turns: number; // đủ số lượt → turn_limit_reached, POST message trả 409
  history_window_turns: number; // số lượt gần nhất gửi nguyên văn cho LLM; lượt cũ hơn được tóm tắt
  turn_limit_reached: boolean;
  created_at: string;
  updated_at: string;
}
export interface ConsultationCreated {
  access_token: string; // gửi lại qua header X-Consult-Token; chỉ trả 1 lần
  consultation: ConsultationOut;
}
export interface NavigatorMessageIn {
  message?: string; // ≤ 2000 ký tự
  answers?: Answer[]; // bảng hỏi nhanh
  model_id?: string; // chọn model thử nghiệm trong danh sách cho phép
  certainty_level?: number; // 1–3, mặc định 3 (GET /navigator/certainty-levels)
}
export interface CertaintyLevelOut {
  level: number;
  label: string;
  llm_receives: string[]; // mô hình nhận được gì
  protections: string[]; // lớp bảo vệ đang bật
  guardrails: boolean;
}
export interface CertaintyLevelsOut {
  default_level: number;
  min_level: number; // NAVIGATOR_MIN_CERTAINTY_LEVEL
  guardrails: string[];
  levels: CertaintyLevelOut[];
}
export interface ServiceOut {
  code: string;
  name: string;
  description: string;
  cancer_types: CancerType[];
}

// ---------- appointments
export interface AppointmentIn {
  service_code: string;
  preferred_date: string; // YYYY-MM-DD, ≥ hôm nay
  reason?: string;
  consultation_id?: string;
}
export interface AppointmentOut {
  id: string;
  patient_id: string;
  patient_name: string;
  consultation_id: string | null;
  service_code: string;
  service_name: string;
  preferred_date: string;
  scheduled_date: string | null;
  reason: string | null;
  priority: BookingPriority;
  status: AppointmentStatus;
  encounter_id: string | null;
  created_at: string;
}
export interface ConfirmAppointmentIn {
  scheduled_date: string;
}

// ---------- reminders
export interface ReminderOut {
  id: string;
  encounter_id: string;
  patient_id: string;
  cancer_type: CancerType;
  method: string;
  due_date: string;
  status: ReminderStatus;
  completed_at: string | null;
  message: string | null;
}

// ---------- Clinical Copilot / encounters
export interface BriefFact {
  text: string;
  event_ids: string[];
}
export interface ClinicalBrief {
  summary: string;
  key_facts: BriefFact[];
  red_flags: RedFlag[];
  risk_factors: RiskFactor[];
  guideline_suggestions: ScreeningSuggestion[];
  questions_to_clarify: string[];
  data_gaps: string[];
  draft_plan: ScreeningPlan | null;
  disclaimer: string;
  generated_at: string;
  model: string;
  trace_id: string;
  trace_events: TraceEvent[];
  provenance?: Provenance | null;
}
export interface EncounterOut {
  id: string;
  appointment_id: string;
  patient_id: string;
  patient_name: string;
  doctor: UserOut | null;
  status: EncounterStatus;
  brief: ClinicalBrief | null; // chỉ bác sĩ
  draft_plan: ScreeningPlan | null; // chỉ bác sĩ
  final_plan: ScreeningPlan | null; // bệnh nhân: chỉ khi finalized
  clinical_notes: string | null; // chỉ bác sĩ
  conclusion: string | null; // lời dặn/kết luận bác sĩ gửi bệnh nhân (khi finalized)
  finalized_at: string | null;
  created_at: string;
  reminders: ReminderOut[];
  disclaimer: string;
  integrity?: "ok" | "mismatch" | "none"; // H1: mismatch = nội dung đã duyệt bị sửa ngoài luồng
  review_seconds?: number | null; // H1: chỉ bác sĩ — từ lúc brief hiển thị tới khi kết thúc khám
}
export interface FinalizeEncounterIn {
  conclusion: string; // bắt buộc
  clinical_notes?: string;
  final_plan?: ScreeningPlan | null; // bỏ trống = dùng draft_plan; null tường minh = không lập kế hoạch
  use_draft?: boolean; // mặc định true khi final_plan không gửi
  follow_up?: { date: string; note?: string } | null; // lịch tái khám → sinh một nhắc lịch cho bệnh nhân
}
export interface CopilotAskIn {
  question: string;
  history: ChatTurn[];
}

// ---------- hồ sơ xuyên suốt
export interface RecordEventOut {
  id: string;
  at: string;
  kind: string; // account.created | consult.summary | red_flag.detected | appointment.* | encounter.* | reminder.* | profile.updated
  summary: string;
  data: Record<string, unknown>;
}
export interface PatientRecordOut {
  user: UserOut;
  profile: PatientProfileOut | null;
  consultations: ConsultationOut[];
  appointments: AppointmentOut[];
  encounters: EncounterOut[];
  reminders: ReminderOut[];
  timeline: RecordEventOut[]; // mới nhất trước
}
export interface PatientListItem {
  user: UserOut;
  profile: PatientProfileOut | null;
  open_appointments: number;
  last_activity: string | null;
}

// ---------- observability
export interface AgentRunOut {
  id: string;
  agent: AgentName;
  trace_id: string;
  patient_id: string | null;
  latency_ms: number;
  generator: string | null; // llm | template | template_fallback | extractive
  red_flag: boolean;
  next_action: NextAction | null;
  insufficient_evidence: boolean;
  guard_blocked: boolean;
  events: TraceEvent[];
  // O1 — gộp từ trace; null = lượt không gọi LLM hoặc chưa biết giá
  model?: string | null;
  prompt_version?: string | null;
  llm_calls?: number | null;
  input_tokens?: number | null;
  output_tokens?: number | null;
  usage_estimated?: boolean | null;
  cost_usd?: number | null;
  fallback_reason?: LlmErrorType | null;
  created_at: string;
  diagnosis?: RunDiagnosis | null; // chẩn đoán từ trace (ai_core.diagnostics)
}
export type RunOutcome = "llm_ok" | "rules_ok" | "safe_stop" | "abstain" | "fallback" | "error";
export interface RunDiagnosis {
  outcome: RunOutcome;
  stage: string | null; // bước gây ra kết cục
  reason: string | null; // mã lý do, vd. uncited, ungrounded_number, llm_rate_limit
  component: string | null; // phần cần sửa
  hint: string | null;
  bottleneck: string | null; // node chậm nhất
  bottleneck_share: number;
  warnings: string[];
  needs_attention: boolean;
}
export interface AgentIssue {
  reason: string;
  count: number;
  stage: string;
  component: string;
}
export type LlmErrorType =
  | "timeout"
  | "rate_limited"
  | "provider_down"
  | "model_missing"
  | "auth_error"
  | "schema_error"
  | "deadline"
  | "unknown";
export type RedFlagSemanticStatus = "off" | "not_loaded" | "on" | "unavailable";
export interface MetricsOut {
  consultations: number;
  linked_consultations: number;
  red_flag_consultations: number;
  booking_suggested: number;
  appointments_by_status: Record<string, number>;
  encounters_finalized: number;
  plans_edited_by_doctor: number;
  agent_runs: number;
  agent_fallback_rate: number;
  agent_insufficient_rate: number;
  agent_latency_ms_p50: number;
  agent_latency_ms_p95: number;
  agent_outcomes?: Partial<Record<RunOutcome, number>>;
  agent_issues?: AgentIssue[]; // xếp theo tần suất
  // O1 — kinh tế (USD). Chỉ cộng lượt đã biết giá; cost_known_ratio = tỉ lệ lượt gọi LLM có giá
  llm_runs: number;
  llm_calls_per_request: number;
  tokens_per_request_p50: number;
  tokens_per_request_p95: number;
  usage_estimated_ratio: number;
  cost_usd_total: number;
  cost_known_ratio: number;
  cost_per_request: number;
  cost_per_successful_task: number;
  cost_per_patient_journey: number;
  // O3 — lỗi LLM (rơi về fallback vì provider), tách khỏi guard chặn nội dung
  llm_error_rate: number;
  llm_errors_by_reason: Partial<Record<LlmErrorType, number>>;
  /** C-4: lớp red-flag ngữ nghĩa; "unavailable" = bật nhưng thiếu model → chỉ còn luật (kèm cảnh báo). */
  red_flag_semantic?: RedFlagSemanticStatus | null;
  alerts: AlertOut[];
  // H1 — automation bias (chỉ đo) và toàn vẹn phê duyệt
  review_seconds_p50: number;
  approved_unedited_rate: number;
  fast_unedited_rate: number; // duyệt < 30 s và không sửa
  review_by_doctor: DoctorReviewOut[];
  approval_integrity_mismatches: number;
}
export interface DoctorReviewOut {
  doctor_id: string;
  finalized: number;
  unedited_rate: number;
  fast_unedited_rate: number;
  review_seconds_p50: number;
}
export interface AlertOut {
  code: string; // probe_<kind> | runs_<kind> | llm_error_rate_high | llm_error_rate_spike | red_flag_semantic_unavailable
  severity: "warning" | "critical";
  message: string;
}

// ---------- chung
export interface Page<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
}
export interface ApiError {
  detail: string;
}
