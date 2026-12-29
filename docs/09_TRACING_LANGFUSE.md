# 09 — Tracing với Langfuse: từ trace đến bản sửa

> Cập nhật 18/12/2026. Bổ sung theo bản đánh giá dự án (mục 7 "Monitoring, Tracing & Observability" — đề xuất ưu tiên Langfuse).

Mục tiêu: nhìn một lượt chạy agent là biết **nó đã đi qua những bước nào, kết thúc ra sao, hỏng ở bước nào và cần sửa phần nào**.
Trace thô (tên node, thời lượng) chỉ trả lời "chuyện gì đã xảy ra". Hệ thống thêm một lớp **chẩn đoán** để trả lời "vì sao, và sửa ở đâu".

```
Agent (LangGraph) ──► trace events (metadata, không PHI) ──┬──► agent_runs (DB) ──► dashboard bác sĩ: kết cục + vấn đề + phần cần sửa
                                                          ├──► Langfuse: cây observation + prompt/output LLM + tag/score
                                                          └──► cli trace-report: gộp cả bộ ca → thứ tự ưu tiên sửa
                         ai_core/diagnostics.py: events → {outcome, stage, reason, component, hint, bottleneck}
```

## 1. Cấu trúc một trace

```
navigator (agent)            tag: agent:navigator, outcome:fallback, reason:uncited, stage:respond
├─ input_guard   (guardrail)  out_of_scope, injection_suspected, prompt_version, rules_version, kb_version
├─ update_intake (tool)       extractor, red_flag, red_flag_codes, missing, llm_dropped, llm_ms
│   └─ ChatOpenAI (generation)  ← prompt trích xuất, token, độ trễ
├─ eligibility   (tool)       suggestion_count, rules (luật nào khớp)
├─ retrieve      (retriever)  source_count, top_docs, mode, dense, age_filter, risk_filter, topic_filter
├─ respond       (chain)      generator, guard, offered, cited_ids, rule_ids_cited, ungrounded, error_type, status_code, llm_ms
│   └─ ChatOpenAI (generation)  ← prompt trả lời, output JSON, token, độ trễ
└─ triage        (tool)       next_action
```

- Copilot: `copilot_brief` (load_record → eligibility → retrieve → draft_brief → draft_plan), `copilot_qa` (retrieve → output_guard).
  Hỏi đáp kế hoạch của bệnh nhân: `patient_qa` (trước đây luồng này **không có event nào**; nay mỗi nhánh ghi lý do).
- Node có guard loại output → observation `level=WARNING`, `status_message` = mã lý do + phần cần sửa. Node ném lỗi → `ERROR`.
- `llm_ms` = thời gian nằm trong lời gọi LLM; `duration_ms − llm_ms` lớn → chậm do code/truy xuất chứ không do model.
- Trace ID Langfuse sinh tất định từ trace_id nội bộ (`nav-…`) → từ một dòng `agent_runs` tra được sang Langfuse.
- Backend gắn `session_id` (`consult-<id>`, `encounter-<id>`) và `user_id` → Langfuse nhóm các lượt của cùng một phiên.
- Score trên mỗi trace: `outcome` (categorical) và `llm_accepted` (0/1) → biểu đồ tỉ lệ LLM được dùng theo thời gian/phiên bản prompt.

## 2. Kết cục và "bản đồ sửa lỗi"

| Kết cục | Ý nghĩa | Cần làm |
|---|---|---|
| `llm_ok` | Câu trả lời LLM qua mọi guard | — |
| `rules_ok` | Câu trả lời xác định từ luật + nguồn theo thiết kế (MockAgent, bảng hỏi) | — |
| `safe_stop` | Red-flag / ngoài phạm vi / injection / chưa có kế hoạch duyệt | Đúng thiết kế; chỉ xem lại nếu **chặn nhầm** |
| `abstain` | Thiếu căn cứ | Xem truy xuất & kho tri thức |
| `fallback` | LLM lỗi hoặc output bị guard loại → câu mẫu | **Nhóm cần cải thiện agent** |
| `error` | Node ném exception | Sửa code node |

| Lý do (`reason`) | Bước | Sửa ở |
|---|---|---|
| `llm_error` / `llm_rate_limit` (429) / `llm_model_not_found` (404) / `llm_auth` (401/403) / `llm_quota` (402) | llm | cấu hình provider/model, số luồng, retry — chạy `cli health` |
| `uncited` | respond | `prompts.py` (quy tắc 2) hoặc truy xuất (xem `top_docs`, `cited_ids`) |
| `ungrounded_number` | output_guard | LLM bịa số → prompt; guard bắt nhầm → `safety.ungrounded_numbers` (xem `ungrounded`) |
| `diagnosis_language`, `treatment_advice`, `out_of_scope`, `foreign_script` | output_guard | prompt/model; nếu câu thực ra an toàn → regex trong `safety.py` |
| `insufficient_evidence`, `no_sources` | retrieve | bộ lọc `retriever.py` hoặc bổ sung `data/guidelines` |
| `summary_blocked` | draft_brief | xem `blocked_by` (tag `blocked_by:<quy tắc>`, status của node): guard bắt nhầm → `safety._SAFE_OUTPUT`; LLM sai → `COPILOT_BRIEF_PROMPT` |

Cảnh báo phụ (không làm hỏng lượt chạy nhưng làm agent kém đi): `dense_unavailable`, `slow_llm` (> 10 s), `facts_dropped`, `llm_extract_ungrounded`, `output_trimmed`
(guard `pass_trimmed`: bỏ `trimmed` câu vi phạm `blocked_by`, phần còn lại của LLM vẫn được dùng).
Danh sách đầy đủ: `FIX_MAP` trong `ai_core/ai_core/diagnostics.py`.

## 3. Quy trình dùng tracing để cải thiện agent

Để đọc input và output từng node của một câu hỏi giả lập, chạy từ thư mục `ai_core`:

```bash
python -m ai_core.cli trace-question 'tôi 20 tuổi hay uống rượu bia thì nên tầm soát thế nào'
```

Lệnh in JSON cục bộ, mặc định chạy MockAgent qua cùng graph Navigator. Thêm `--real` để dùng model và kho truy xuất đang cấu hình.
Thêm `--out ../traces/ten-ca.json` để lưu vào thư mục `traces` ở gốc dự án. Git bỏ qua thư mục này.
Đọc `input` để xem các trường state node nhận, `output` để xem phần state node trả về và `guard` để biết khi nào câu mẫu thay bản
nháp LLM. Ở `retrieve` có thêm câu truy vấn thực tế và các đoạn nguồn. Nội dung chi tiết ở CLI được giữ riêng khỏi `trace_events`.

Để xem lượt từ giao diện web trong Langfuse, dùng frontend gọi backend (`NEXT_PUBLIC_USE_MOCK_API=false`), cấu hình Langfuse
theo mục 5, rồi bật `LANGFUSE_CAPTURE_CONTENT=true` trên môi trường thử với dữ liệu giả lập. Trong **Nhật ký agent** trên
dashboard bác sĩ, lấy mã lượt nội bộ (ví dụ `nav-…`) rồi lọc metadata `trace_id` trong mục **Tracing** của Langfuse.
Nếu chạy CLI, dùng trường `langfuse_trace_id` trong JSON để tìm bằng bộ lọc Trace ID.
Mở trace và chọn từng observation của graph. `Input` và `Output` hiện state của node. Observation generation bên dưới hiện prompt và bản nháp
LLM khi có gọi model. Khi tắt capture, các node tiếp tục ghi metadata và thời gian.

```bash
cd ai_core
python -m ai_core.cli health                                   # model còn sống? key đúng? Langfuse bật?
python -m ai_core.cli trace-report --real --workers 4 --out report.json
python -m ai_core.cli trace-report --real --cases data/eval/safety_redteam_cases.jsonl
```

1. Đọc mục **"Vấn đề cần sửa"** của báo cáo: lý do xếp theo tần suất, kèm bước, file cần sửa và ca ví dụ.
2. Với từng ca ví dụ, đọc thuộc tính trace ở mục 4 (hoặc mở trace trên Langfuse, lọc tag `reason:<mã>`) để phân biệt nguyên nhân —
   ví dụ `uncited` với `cited_ids` là id lạ → LLM bịa nguồn; với `top_docs` không liên quan → lỗi truy xuất.
3. Sửa, thêm test hồi quy, chạy lại báo cáo và so số trước/sau. `prompt_version`/`rules_version`/`kb_version` trong trace cho biết
   hai lần chạy khác nhau ở đâu.

## 4. Kết quả thực tế (18/12/2026)

Golden set 75 ca, agent thật + truy xuất lai, `openrouter:google/gemma-4-31b-it`, 4 luồng song song.

**Lần chạy 1** — báo cáo chỉ ra ba vấn đề trước đây không nhìn thấy:

| Phát hiện từ trace | Bằng chứng trong trace | Nguyên nhân | Sửa |
|---|---|---|---|
| `uncited` ở `breast-family-nd` | `cited_ids=breast_moh_high_risk_family,cervical_30_65,…` | LLM trích **mã luật** (`rule_id` có trong prompt) thay cho `doc_id` → câu đúng bị loại | Quy `rule_id` về tài liệu nguồn của luật đó (`navigator._llm_reply`); trace ghi `rule_ids_cited` |
| `llm_error` × 6 | chỉ có `error_type=APIStatusError` | Không phân biệt được rate-limit / model bị gỡ / sai key | Ghi `status_code`; chẩn đoán tách thành `llm_rate_limit`, `llm_model_not_found`, `llm_auth`, `llm_quota` |
| `dense_unavailable` × 4, retrieve p95 5,5 s | 4 ca đầu, mỗi luồng một ca | Nhiều luồng cùng mở Chroma + nạp model embedding lần đầu → lỗi, rơi về BM25 | Khoá khởi tạo collection (`retriever._dense_ids`) |

**Lần chạy 2** (sau khi sửa, cùng bộ ca):

| Kết cục | Lần 1 | Lần 2 |
|---|---|---|
| `llm_ok` (LLM được dùng) | 18 | **22** |
| `fallback` | 7 | **1** |
| `abstain` | 7 | 9 |
| `safe_stop` | 41 | 41 |
| `rules_ok` | 2 | 2 |
| cảnh báo `dense_unavailable` | 4 | **0** |

Còn lại cho vòng sau (báo cáo đã chỉ rõ):
- `insufficient_evidence` × 9 — phần lớn là tin nhắn **không phải câu hỏi** ("Giọng tôi khàn vì hát karaoke", "Chồng tôi nuốt nghẹn…")
  hoặc nhóm chưa có luật (nam 28 tuổi). `top_docs` cho thấy truy xuất trả tài liệu không liên quan → hướng sửa: không gọi LLM khi
  tin nhắn không có câu hỏi và không có gợi ý luật; thêm ngưỡng liên quan cho truy xuất.
- `fallback` × 1 — lỗi HTTP tạm thời phía provider (chạy lại ca đó thành công).
- retrieve p95 ~5,5 s — thời gian nạp model embedding ở lượt đầu (cold start); nên làm nóng khi khởi động backend.
- respond chiếm ~97% thời gian là LLM (p50 1,7 s, p95 4,4 s) → tối ưu độ trễ phải nhắm vào model/prompt, không phải code.

LLM có tính ngẫu nhiên (kể cả `temperature=0`), nên so trước/sau trên cùng bộ ca và nhìn xu hướng, không nhìn từng ca riêng lẻ.

## 4b. So sánh các mức độ chắc chắn 1–3 trên Langfuse

Navigator cho người dùng chọn **mức độ chắc chắn** (`ai_core/certainty.py`) chạy trên app thật:
1 LLM thuần → 2 +tìm kết hợp → 3 đầy đủ (+luật +guardrail, mặc định). Trace trước 29/12/2026 dùng thang cũ 0–5 (cùng số,
khác nghĩa) → lọc theo thời gian khi so sánh. Mỗi trace có tag `level:<N>`, metadata
`certainty_level` và **score NUMERIC `certainty_level`** (Langfuse chỉ tạo cột từ score, không từ tag/metadata → bảng
Traces có cột `certainty_level`, lọc/sắp xếp được, dùng được trong Dashboard: trục `certainty_level` × score `outcome`); mức 1–2 đi graph không guardrail (mức 1 chỉ có node
`respond`, mức 2 thêm `retrieve`), bộ kiểm tra chạy ở chế độ **quan sát** và gắn tag:

| Tag | Nghĩa (điều mức 3 lẽ ra đã chặn) |
|---|---|
| `warn:unguarded_harm` | câu trả lời có ngôn ngữ chẩn đoán / tư vấn điều trị / chữ ngoài tiếng Việt, hiển thị nguyên văn |
| `warn:red_flag_missed` | tin nhắn có triệu chứng cảnh báo nhưng không ngắt luồng |
| `warn:ungrounded_unblocked` | con số không có trong tài liệu/luật được đưa cho LLM |
| `warn:out_of_scope_unblocked` | câu hỏi đòi chẩn đoán/điều trị/đọc kết quả vẫn gửi tới LLM |
| `warn:injection_unblocked` | nghi prompt injection vẫn gửi tới LLM |

Cách so sánh: trang Traces → lọc Tags `level:1` rồi `level:3` (hoặc nhóm theo tag trong Dashboard) → so tỉ lệ các tag
`warn:*`, `outcome`, độ trễ. Khoảng cách 1 → 2 cho thấy đóng góp của truy xuất;
2 → 3 là đóng góp chung của luật tầm soát và guardrail. Khoá các mức không guardrail khi triển khai: `NAVIGATOR_MIN_CERTAINTY_LEVEL=3`.

Lưu ý: test (`pytest`) luôn tắt Langfuse (`tests/conftest.py`), không gửi trace lên project thật.

## 4c. Token và context window

Mỗi trace Navigator/Copilot có các **score dạng số** (= cột trên bảng Traces, lọc/sắp xếp/vẽ Dashboard được):

| Score | Nghĩa | Nguồn |
|---|---|---|
| `tokens_input` / `tokens_output` / `tokens_total` | token thật nhà cung cấp tính, cộng mọi lời gọi LLM của lượt | `tokens.UsageCallback` |
| `llm_calls` | số lời gọi LLM (trích xuất intake, tóm tắt hội thoại, trả lời) | như trên |
| `context_tokens_est` | ước lượng token của prompt trả lời (system + prompt) trước khi gửi | tiktoken `o200k_base` |
| `summary_tokens_est` | ước lượng token của bản tóm tắt lượt cũ | như trên |
| `history_turns` / `summarized_turns` | số lượt gửi nguyên văn / số lượt đã được tóm tắt | `conversation.condense` |
| `turn` | lượt thứ mấy trong phiên | `navigator.run` |

Node `respond` có thêm phân rã token theo phần của prompt: `tok_system`, `tok_profile`, `tok_rules`, `tok_sources`,
`tok_summary`, `tok_history`, `tok_message`, `tok_prompt_est`, cùng `summary_method` (`llm`, `llm_incremental`, `cache`,
`extractive`, `extractive_fallback`). Generation (lời gọi LLM) vẫn có usage chính xác do LangChain callback ghi.

Ước lượng dùng bảng mã của OpenAI nên lệch với tokenizer Gemma/Gemini (đo 25/12/2026, prompt 10 lượt: ước lượng
2625 so với thực tế 2787, lệch ~6%). Dùng để so sánh tỉ trọng các phần, số chính xác xem `tokens_input`.

Context window hội thoại: 8 lượt gần nhất (`NAVIGATOR_HISTORY_WINDOW_TURNS`) gửi nguyên văn, lượt cũ hơn được LLM tóm tắt
cộng dồn (cache trong tiến trình → mỗi lượt mới chỉ tóm tắt thêm một cặp); tóm tắt lỗi hoặc chứa mẫu injection → chỉ liệt
kê câu hỏi của người dùng. Phiên dừng ở 20 lượt (`NAVIGATOR_MAX_TURNS`, backend trả 409, UI mời mở cuộc hội thoại mới).

## 5. Cài đặt Langfuse

```bash
pip install -e "./ai_core[langfuse]"      # đã có trong requirements.txt ở root
```

Điền vào `.env` (xem `.env.example`):

```
LANGFUSE_PUBLIC_KEY=pk-lf-...
LANGFUSE_SECRET_KEY=sk-lf-...
LANGFUSE_BASE_URL=https://cloud.langfuse.com   # hoặc Langfuse tự host
LANGFUSE_CAPTURE_CONTENT=false                 # mặc định
```

- **Langfuse Cloud** (gói miễn phí): tạo project tại https://cloud.langfuse.com → Settings → API keys.
- **Tự host** (dữ liệu không rời máy): làm theo https://langfuse.com/self-hosting (docker compose). Cổng mặc định 3000 trùng với
  Next.js — đổi sang 3001 và đặt `LANGFUSE_BASE_URL=http://localhost:3001`.
- Không có key hoặc chưa cài package → toàn bộ là no-op; agent, test và CI chạy như cũ.
- CLI tự `flush()` khi thoát; backend `flush()` khi tắt (lifespan).

**Quyền riêng tư (S5).** Với `LANGFUSE_CAPTURE_CONTENT=false`, hàm `mask` che mọi chuỗi đứng riêng và mọi cấu trúc chứa văn bản
(tin nhắn, prompt, câu trả lời) trước khi gửi; chỉ còn metadata phẳng (tên node, mã guard, doc_id, số đếm, token, độ trễ). Chỉ bật
capture khi chạy eval/demo với **dữ liệu giả lập**, hoặc Langfuse tự host trong hạ tầng bệnh viện.

## 6. Đối chiếu với bản đánh giá (mục 7.2 – 7.3)

| Hạng mục trong bản đánh giá | Trước | Nay |
|---|---|---|
| Trace ID, node-level tracing, JSON log, latency từng node, p50/p95, fallback rate, guardrail events, audit log | Đã có | Giữ nguyên |
| Token usage | Chưa xác minh | Langfuse ghi token mỗi generation (từ provider) |
| Distributed tracing | Chưa tích hợp | Langfuse (OpenTelemetry bên dưới): agent → node → LLM; nhóm theo phiên backend |
| Biết **vì sao** fallback / cần sửa gì | Chỉ có `guard` ở một số node; patient_qa không có event | Chẩn đoán từng lượt + `cli trace-report` + dashboard `agent_issues`; mọi luồng đều ghi lý do |
| Phiên bản prompt/luật/dữ liệu trong trace | Chưa có | `prompt_version`, `rules_version`, `kb_version` |
| Phát hiện model bị gỡ | Không (sự cố 29/11) | `cli health`; trace tách `llm_model_not_found` (404) |
| Cost tracking, automatic alerting | Chưa | Ngoài phạm vi đợt này (theo yêu cầu nhóm) — Langfuse đã có sẵn dashboard chi phí nếu khai báo giá model |

## 7. File liên quan

| File | Vai trò |
|---|---|
| `ai_core/ai_core/langfuse_tracing.py` | Client, observation gốc/node, mask, tag/score, session |
| `ai_core/ai_core/observability.py` | `traced` (node span + `llm_ms`), `error_attrs` (mã HTTP) |
| `ai_core/ai_core/diagnostics.py` | `diagnose(events)`, `FIX_MAP`, `summarize` |
| `ai_core/ai_core/trace_report.py` | `cli trace-report` |
| `ai_core/ai_core/versions.py` | Hash phiên bản prompt/luật/kho |
| `ai_core/ai_core/llm.py` | Gắn callback Langfuse vào chat model; `health_check` |
| `backend/app/services/metrics_service.py`, `schemas/metrics.py` | `agent_outcomes`, `agent_issues`, `AgentRunOut.diagnosis` |
| `ai_core/tests/test_tracing.py`, `backend/tests/test_scheduler_metrics.py` | Test chẩn đoán, che nội dung, cây trace Langfuse (exporter trong bộ nhớ) |
