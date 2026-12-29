# Guide: Module 1 — AI Core & Data (Tuyền)

**Bạn sở hữu:** `ai_core/`. **Bạn cung cấp cho backend:** package `ai_core` với interface trong
[`AI_CORE_CONTRACT.md`](../protocols/AI_CORE_CONTRACT.md) (nguồn sự thật: `ai_core/ai_core/schemas.py`).
**Bạn không chờ ai:** backend/frontend chạy bằng `MockAgent` (cùng pipeline, không gọi LLM).

Đọc kèm: [`05_AGENT_RELIABILITY.md`](../05_AGENT_RELIABILITY.md) (kỹ thuật độ tin cậy), [`ai_core/FILE_MAP.md`](../../ai_core/FILE_MAP.md)
(bản đồ file), [`08_KNOWLEDGE_DATA.md`](../08_KNOWLEDGE_DATA.md) (hiện trạng kho dữ liệu).

## 0. Chạy lần đầu

```bash
# từ gốc repo, venv ở .venv/ (xem README.md)
python -m pip install -r requirements.txt     # hoặc: cd ai_core && pip install -e ".[dev,local-embed,openai]"
cd ai_core
pytest -q                                      # luật, RAG, guardrail, fallback, hồi quy tiếng Việt, eval
python -m ai_core.cli demo                     # MockAgent: Navigator + Copilot brief, ca nữ 45 tuổi
python -m ai_core.cli demo --case lung|red-flag|ask
python -m ai_core.cli eval                     # golden set 40 ca
```

> `langchain-openai` (extra `openai`) là phụ thuộc **bắt buộc trên thực tế**: `LLM_PROVIDER` mặc định là `google` (endpoint tương thích OpenAI), và
> `tests/test_safety_output.py` khởi tạo client thật để kiểm timeout/retry. Chỉ cài `[dev]` → 1 test fail.

## 1. Kiến trúc hiện tại

Hai agent LangGraph dùng chung `tools/`, `rag/`, `guardrails/`, `observability.py`; khác prompt, quyền và chính sách.

| Agent | Graph | File |
|---|---|---|
| Navigator (người dân, ẩn danh) | `input_guard → update_intake ─(red-flag)→ triage` · `→ eligibility → [retrieve] → respond → triage` | `agents/navigator.py` |
| Clinical Copilot (bác sĩ) | `load_record → eligibility → retrieve → draft_brief → draft_plan` · hỏi đáp: `ask()` | `agents/copilot.py` |

- `api.py` là cửa duy nhất cho backend: `get_agent()` trả `Agent` (LLM thật) hoặc `MockAgent` (`USE_MOCK_AGENT=true`).
  `MockAgent = Agent(use_llm=False, dense=False)` → hành vi an toàn của mock **trùng** agent thật, chỉ khác bước sinh văn bản.
- **Luật trước, LLM sau.** Quyết định y khoa (đối tượng, tuổi, chu kỳ, red-flag, điều hướng) là luật; LLM chỉ diễn giải.
- **Fail-safe.** LLM lỗi / timeout (20 s, 1 lần thử lại) / bị guard chặn → câu trả lời mẫu xác định, trace ghi
  `generator=template_fallback`. Không bao giờ raise lỗi LLM ra backend; lỗi nội bộ khác → `AgentError` (backend trả 502).

### Tools (thuần Python, test không cần LLM)

| Tool | Việc | Dữ liệu |
|---|---|---|
| `tools/intake.py` | Trích xuất tuổi, giới, tiền sử gia đình, hút thuốc/gói-năm, viêm gan, xơ gan… (có/không dấu, phủ định, "tôi" vs người thân). LLM chỉ điền chỗ trống | — |
| `tools/red_flag_detector.py` | Red-flag từ bảng hỏi + văn bản tự do, có xử lý phủ định | `data/red_flags.json` (6 nhóm) |
| `tools/eligibility.py` | Luật tầm soát → `ScreeningSuggestion` có nguồn + `RiskFactor`; luật trỏ sai `doc_id/section` → lỗi khi load | `data/screening_rules.json` (8 luật) |
| `tools/triage.py` | `next_action` + dịch vụ gợi ý | `data/services.json` (9 dịch vụ) |
| `tools/questionnaire.py` | Bảng hỏi nhanh, `depends_on` | `data/questionnaire.json` (14 câu) |
| `tools/patient_qa.py`, `tools/education.py` | Hỏi đáp trong phạm vi kế hoạch đã duyệt; nội dung giáo dục từ guideline | `data/guidelines/` |
| `tools/booking.py`, `tools/recall_reminder.py` | Tính chu kỳ nhắc, soạn lời nhắc | — |

### RAG (`rag/`)
`corpus.py` (đọc Markdown + frontmatter, chunk theo `## `, cửa sổ 400/40 từ, header ngữ cảnh) → `lexical.py` (BM25 bỏ dấu + bigram)
+ Chroma (`ingest.py`, `embeddings.py`) → `retriever.py` (lọc giới/tuổi/loại ung thư, RRF k=60, top-k `RAG_TOP_K`).
Chưa ingest / thiếu model embedding → tự hạ về BM25 (`mode=lexical`, `dense=unavailable`).

### Guardrails (`guardrails/`)
Input: `is_out_of_scope_request` (chẩn đoán / đọc kết quả / điều trị), `looks_like_prompt_injection`.
Output: `find_diagnosis_language`, `ungrounded_numbers` (kể cả số viết bằng chữ), whitelist trích dẫn, `validate_plan`
(backend dùng lại khi bác sĩ sửa kế hoạch). Prompt nằm hết ở `prompts.py` để audit.

## 2. Cấu hình LLM

`llm.py::get_chat_model()` đọc `LLM_PROVIDER` từ `.env` ở gốc repo:

| Provider | Gói | Ghi chú |
|---|---|---|
| `google` (mặc định) | `langchain-openai` | Google AI Studio, `GOOGLE_API_KEY`, model `gemini-3.1-flash-lite` |
| `openrouter` | `langchain-openai` | endpoint tương thích OpenAI, key `sk-or-…` |
| `openai` | `langchain-openai` | |
| `anthropic` | `langchain-anthropic` | |
| `ollama` | `langchain-ollama` (extra `ollama`) | chạy offline, không có `max_retries` |

Embedding: `EMBEDDING_PROVIDER=local` (sentence-transformers đa ngôn ngữ, lần đầu cần mạng để tải model) hoặc `openai`.
Kiểm tra nhanh agent thật: `python -m ai_core.cli demo --real` phải in `"generator": "llm"`. Thấy `template_fallback` +
`guard=llm_error` → xem log `navigator_llm_unavailable` (sai key, hết quota, hoặc model không tồn tại — model `:free` trên
OpenRouter có thể bị gỡ bất kỳ lúc nào). Chỉ dùng hồ sơ giả khi gọi LLM bên thứ ba.

## 3. Thêm / sửa dữ liệu tri thức

Quy trình chi tiết: [`ai_core/data/guidelines/README.md`](../../ai_core/data/guidelines/README.md). Tóm tắt:

1. Tài liệu gốc + `source.yaml` (xuất xứ, phiên bản, **giấy phép**) vào `data/raw_data/`.
2. Biên tập bản tóm tắt **chỉ phần khuyến nghị tầm soát cho người chưa có triệu chứng** → `data/guidelines/<cancer>_<source>_<year>.md`
   với frontmatter bắt buộc `cancer_type, source, url, gender, risk_level, language` (+ nên có `min_age, max_age, jurisdiction,
   publication_date, review_status`).
3. Nếu thêm luật: sửa `screening_rules.json`, trỏ đúng `doc_id` + `section` (thêm `extra_sections` nếu nhóm nguy cơ, phương pháp hay chu kỳ nằm ở mục khác cùng tài liệu; test kiểm đoạn trích chứng minh được luật); thêm ca vào `data/eval/navigator_cases.json`.
4. `pytest -q && python -m ai_core.cli eval` phải giữ red-flag recall 100%, citation validity 100%, diagnosis-language 0%.
5. `python scripts/ingest.py --reset` để dựng lại Chroma (thư mục `vector_store/` không commit).

Bộ `vinh-data/` (PR #11) **chưa được nối** vào pipeline và có nội dung ngoài phạm vi — xem `08_KNOWLEDGE_DATA.md` trước khi dùng.

## 4. Định nghĩa "xong" cho khối AI

- Output validate được bằng schema (`NavigatorReply`, `ClinicalBrief`, `QuestionAnswer`… `model_validate` không lỗi).
- Mỗi `ScreeningSuggestion` / `PlanItem` có ≥ 1 `Source` trỏ tới tài liệu có thật trong `data/guidelines/`.
- Thay đổi red-flag: thêm ca dương tính **và** ca phủ định/âm tính vào golden set.
- Prompt mới không chứa ngôn ngữ chẩn đoán; guardrail test pass; eval không giảm chỉ số.

## 5. Đừng làm

- Đừng import gì từ `backend/`. AI Core chạy độc lập.
- Đừng để LLM quyết định red-flag, mốc tuổi hay chu kỳ. LLM **không được** hạ cấp cảnh báo hay thêm mục gợi ý.
- Đừng đưa vào RAG nội dung chẩn đoán, đọc kết quả (vd. phân loại nốt phổi Lung-RADS), điều trị — kể cả từ nguồn chính thống.
- Đừng ghi nội dung hội thoại/hồ sơ vào trace (`observability.py`).
