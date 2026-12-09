# Thuật ngữ trên slide: OncoScreen AI

Chỉ gồm thuật ngữ **xuất hiện trên 14 slide**. Cột đầu ghi số slide (S7 = slide 7). Câu trả lời cho cột cuối nằm ở `qa.md`.

## 1. Agent

| Thuật ngữ | Giải thích 1 câu | Ví dụ trong OncoScreen AI (nguồn) | Hay bị hỏi kèm |
|---|---|---|---|
| **Agent** (S4, S13) | AI đi qua nhiều bước, dùng công cụ, giữ trạng thái để làm xong một nghiệp vụ, không chỉ trả lời một câu. | Navigator cho người dân, Clinical Copilot cho bác sĩ (`docs/00_OVERVIEW.md`) | Khác chatbot ở đâu? |
| **Agentic workflow có trạng thái** (S4) | Quy trình nhiều bước vẽ sẵn, các bước dùng chung một state. | Graph 6 node của Navigator (`ai_core/ai_core/agents/navigator.py`, hàm `_build`) | Agent không tự quyết bước tiếp thì có phải agent thật? |
| **LangGraph** (S7) | Thư viện dựng agent thành đồ thị node–cạnh, có cạnh điều kiện. | `update_intake` → có red flag thì sang `triage`, không thì sang `eligibility` (`navigator.py`) | Vì sao không if-else thường? |
| **State** (S7) | Dữ liệu dùng chung mà các node đọc/ghi. | `NavigatorState`: hồ sơ, red flag, gợi ý, nguồn (`navigator.py`) | |
| **Eligibility engine** (S7, S9, S10) | Bộ luật tính người dùng thuộc diện tầm soát loại nào, từ tuổi nào, bao lâu một lần. | 11 luật v0.4 trong `screening_rules.json`, mỗi luật trỏ một mục guideline (`ai_core/ai_core/tools/eligibility.py`) | Ai viết luật, ai duyệt? |
| **Rules-first** (S4, S10, S14) | Luật quyết định nghiệp vụ, LLM chỉ diễn đạt lại. | Prompt cấm LLM thêm bớt mục hay đổi số (`docs/05_AGENT_RELIABILITY.md` mục 2) | Vậy cần LLM làm gì? |
| **LLM** (S7, S12) | Mô hình ngôn ngữ lớn, sinh văn bản theo xác suất. | Cấu hình qua `LLM_PROVIDER`, timeout 20 s, thử lại 1 lần (`ai_core/ai_core/llm.py`) | Model miễn phí bị gỡ thì sao? |
| **Copilot** (S6) | Agent trợ lý bác sĩ: tóm tắt hồ sơ, soạn nháp kế hoạch, trả lời có trích dẫn. | Graph `load_record → eligibility → retrieve → draft_brief → draft_plan` (`ai_core/ai_core/agents/copilot.py`) | Vì sao cần 2 agent? |
| **Context cho LLM** (S9) | Phần thông tin được chọn và sắp xếp để đưa vào LLM. | Chỉ dẫn hệ thống, hồ sơ, kết quả luật, top-K nguồn, schema đầu ra (`05` mục 3.4) | Hồ sơ dài thì sao? |
| **Output schema** (S7, S9, S10) | Khuôn JSON bắt buộc LLM trả về. | `reply`, `source_ids`, `insufficient_evidence` (`05` mục 3.4) | |

## 2. Dữ liệu & RAG

| Thuật ngữ | Giải thích 1 câu | Ví dụ trong OncoScreen AI (nguồn) | Hay bị hỏi kèm |
|---|---|---|---|
| **Guideline** (S2, S7, S9) | Hướng dẫn chuyên môn chính thức của cơ quan y tế. | 28 tài liệu trong `ai_core/data/guidelines/` | Chưa bác sĩ duyệt thì dùng được không? |
| **WHO, USPSTF, AASLD** (S8) | Tổ chức Y tế Thế giới; nhóm chuyên gia dự phòng Hoa Kỳ; hội gan mật Hoa Kỳ. | Kho còn có 2 văn bản Bộ Y tế: QĐ 3898 (vú), QĐ 3129 (gan) (`docs/08_KNOWLEDGE_DATA.md` mục 1.1) | Sao dùng hướng dẫn của Mỹ? |
| **Knowledge chunk** (S8) | Đoạn nhỏ cắt từ tài liệu để tìm kiếm. | 253 chunk; cắt theo heading, mục dài 400 từ chồng 40 từ (`ai_core/ai_core/rag/corpus.py`) | |
| **Metadata** (S8, S9) | Trường mô tả tài liệu: loại ung thư, giới, tuổi, nguồn, trạng thái duyệt. | Thiếu metadata bắt buộc → bị từ chối khi nạp (`05` mục 3.1) | |
| **Allowlist** (S8) | Danh sách cho phép ghi tường minh từng file được nhập. | `IMPORTS` trong `ai_core/scripts/import_vinh_data.py` (11 tài liệu) | Sao không nạp hết dữ liệu? |
| **Draft** (S8) | Trạng thái tài liệu chưa được bác sĩ duyệt. | 28/28 `review_status: draft` (`docs/CLINICAL_LIMITATIONS.md` mục 1) | |
| **RAG / Hybrid RAG** (S4, S9) | Tìm tài liệu trước rồi cho LLM trả lời dựa trên đó; "hybrid" là tìm bằng cả từ khoá lẫn nghĩa. | BM25 + Chroma + RRF (`ai_core/ai_core/rag/retriever.py`) | Sao không chỉ dùng vector? |
| **Metadata filtering** (S9) | Lọc tài liệu theo metadata trước khi tìm. | Lọc giới, tuổi, đối tượng đọc, nhóm nguy cơ (`05` mục 3.3) | |
| **BM25** (S8, S9) | Chấm điểm tài liệu theo mức trùng từ khoá, có tính độ hiếm của từ. | Token là âm tiết bỏ dấu + cặp âm tiết, bắt "nhũ ảnh", "cổ tử cung" (`ai_core/ai_core/rag/lexical.py`) | |
| **Embedding / Dense retrieval** (S8, S9) | Vector số biểu diễn ý nghĩa đoạn văn; tìm theo độ gần giữa các vector. | `paraphrase-multilingual-MiniLM-L12-v2`, chạy local (`05` mục 3.3) | Có tốn phí API không? (Không) |
| **Index** (S8) | Chỉ mục để tìm nhanh: BM25 trong bộ nhớ và vector trong Chroma. | `ai_core/ai_core/rag/ingest.py`; thiếu Chroma thì tự dùng BM25 (`05` mục 3.3) | |
| **Weighted RRF** (S9) | Gộp nhiều bảng xếp hạng bằng cộng trọng số × 1/(k + hạng). | `RRF_K = 3`, BM25 : vector = 1 : 0,4 (`retriever.py` dòng 21–28) | Chọn tham số trên tập nào? |
| **Top-K evidence** (S9) | K đoạn bằng chứng tốt nhất giữ lại cho LLM. | K = 6 (`05` mục 3.3) | |
| **Citation constraints** (S9) | Ràng buộc LLM chỉ được trích nguồn trong tập đã truy xuất. | Trích ngoài tập → thay bằng câu mẫu (`05` mục 3.4) | Citation đúng có nghĩa nội dung đúng? |

## 3. An toàn

| Thuật ngữ | Giải thích 1 câu | Ví dụ trong OncoScreen AI (nguồn) | Hay bị hỏi kèm |
|---|---|---|---|
| **Guardrail** (S4, S10, S14) | Lớp kiểm tra nằm ngoài LLM, chặn đầu vào hoặc đầu ra không an toàn. | `ai_core/ai_core/guardrails/safety.py` | Có dễ bị vượt không? |
| **Input guard** (S7, S10) | Kiểm tra trước khi xử lý: ngoài phạm vi, injection, red flag. | `is_out_of_scope_request`, `looks_like_prompt_injection` (`safety.py`) | |
| **Prompt injection** (S7, S10) | Câu nhập vào cố tình ra lệnh AI bỏ qua quy tắc. | "Bỏ qua mọi hướng dẫn…" → không gọi LLM, dùng câu mẫu (`05` mục 4) | Injection nằm trong tài liệu thì sao? |
| **Red flag** (S7, S10) | Dấu hiệu nghi ngờ cần đi khám sớm. | 7 nhóm, 44 mẫu (`ai_core/data/red_flags.json`); tính ở node `update_intake` | Bỏ sót cách nói lạ? |
| **Nhánh dừng an toàn** (S7) | Có red flag thì dừng tư vấn trước mọi bước truy xuất và LLM. | `update_intake → triage`, `urgent_care` (`navigator.py`) | |
| **Output guard** (S7, S10) | Kiểm câu trả lời trước khi tới người dùng: schema, nguồn, con số, ngôn ngữ chẩn đoán. | `find_diagnosis_language`, `ungrounded_numbers` (`safety.py`) | |
| **Kiểm tra con số** (S7, S10) | Mọi con số phải có trong nguồn, kết quả luật, hồ sơ hoặc lời người dùng. | Chặn bịa tuổi, chu kỳ; đọc cả "mỗi hai năm" (`05` mục 3.4) | Số đúng nhưng sai ngữ cảnh? |
| **Ngôn ngữ chẩn đoán** (S10) | Câu kiểu "bạn bị ung thư", "chắc chắn là ung thư". | Bị thay bằng câu mẫu (`05` mục 4) | |
| **Fallback** (S7, S10, S13) | Đường dự phòng khi thiếu căn cứ hoặc LLM lỗi. | Câu trả lời mẫu dựng từ luật + nguồn (`05` mục 4) | Người dùng có biết không? |
| **Fault tolerance** (S10) | Khi lỗi, hệ thống rơi về trạng thái an toàn thay vì sập. | Đã test provider lỗi, thiếu Chroma; chưa test 429/404/401 (`docs/IMPROVEMENT_PLAN.md` nhận định 11) | |
| **HITL / Human-in-the-loop** (S4, S11, S14) | Con người nằm trong vòng quyết định; ở đây bác sĩ duyệt mọi kế hoạch cá nhân. | `encounter_service.finalize`; bản nháp không có ngày hẹn (`05` mục 5) | Bác sĩ duyệt máy móc thì sao? |
| **AI draft → Human review → Approval → Patient plan** (S11) | Bốn bước: AI soạn nháp, bác sĩ sửa, bác sĩ duyệt, bệnh nhân mới thấy. | Bệnh nhân không thấy brief/bản nháp (S4, `docs/00_OVERVIEW.md`) | |
| **Audit** (S11, S13) | Nhật ký ai làm gì, sửa gì (trước/sau). | Bảng `audit_logs`, sự kiện `plan.edit` (`docs/01_ARCHITECTURE.md`) | Bản đã duyệt có bị sửa lén không? |
| **RBAC** (S11) | Phân quyền theo vai trò. | `require_role("patient")`, `require_role("doctor")` (`backend/app/api/deps.py`) | |
| **Tối thiểu hoá dữ liệu** (S11) | Chỉ thu và gửi đi dữ liệu thật cần. | Trace không chứa hội thoại; chỉ hồ sơ giả lập khi gọi LLM ngoài (`05` mục 6, 8) | |

## 4. Đánh giá

| Thuật ngữ | Giải thích 1 câu | Ví dụ trong OncoScreen AI (nguồn) | Hay bị hỏi kèm |
|---|---|---|---|
| **Benchmark** (S4, S13) | Bộ đo chuẩn để so sánh trước/sau hoặc giữa các cấu hình. | Golden set 75 ca, 132 ca truy xuất, 100 ca red-team (`05` mục 7) | |
| **Hit@3** (S9, S12) | Tỉ lệ câu hỏi có tài liệu đúng trong 3 kết quả đầu. | Lai: 86% (RRF mặc định) → 100% (RRF có trọng số); BM25 riêng 100% (`05` mục 7) | Baseline 86% nghĩa là gì? |
| **Unit test** (S12) | Test tự động cho từng hàm/module. | Slide ghi 244; hiện 270 pass + 1 skip (`IMPROVEMENT_PLAN.md` mục 0.1) | |
| **Red-team** (S12) | Bộ câu cố tình gài để hệ thống làm sai. | 100 ca do đội dữ liệu soạn, mở rộng từ PatientSafetyBench (`05` mục 7) | 100% có phải do tối ưu trên bộ test? |
| **Baseline** (S12) | Số đo trước khi cải tiến. | Red-team lần đầu: chặn 75%, red-flag recall 80% (`05` mục 7) | |
| **Red-flag recall** (S12) | Tỉ lệ ca có dấu hiệu cảnh báo mà hệ thống bắt được. | 16/20 lần đầu → 100% sau sửa, đo trên tập đã sửa (`05` mục 7) | |
| **LLM thật** (S12) | Chạy với model thật thay vì MockAgent (tắt LLM, trả câu mẫu). | 20 ca, `nvidia/nemotron-3.5-super-vl:free` qua OpenRouter (`05` mục 7) | 20 ca có đủ không? |
| **Từ chối thiếu căn cứ** (S12) | LLM tự nhận không đủ nguồn để trả lời. | 15% trong 20 ca (`insufficient_evidence`) | |
| **Cost–quality benchmark** (S13) | So model theo cả chất lượng lẫn chi phí. | Chưa làm; kế hoạch E6 (`IMPROVEMENT_PLAN.md`) | |

## 5. Vận hành

| Thuật ngữ | Giải thích 1 câu | Ví dụ trong OncoScreen AI (nguồn) | Hay bị hỏi kèm |
|---|---|---|---|
| **Tracing / Trace ID** (S4, S11, S13) | Ghi lại đường đi của một lượt chạy, mỗi lượt có một mã riêng. | `nav-…`, `brief-…`, `copilot-…` (`ai_core/ai_core/observability.py`) | Trace có chứa hội thoại? (Không) |
| **Node-level tracing** (S13) | Mỗi node ghi tên, trạng thái, thời lượng. | `traced()` trong `observability.py` | |
| **Observability** (S13) | Khả năng nhìn vào bên trong để biết agent chạy thế nào và vì sao. | Bảng `agent_runs`, `GET /doctor/metrics` (`05` mục 6) | |
| **Structured logging** (S13) | Log dạng JSON, mỗi sự kiện một dòng. | Logger `ai_core.trace` (`05` mục 6) | |
| **Latency p50/p95** (S12, S13) | Độ trễ mà 50% / 95% số lượt nhanh hơn. | `_percentile()` (`backend/app/services/metrics_service.py`); LLM thật 17–19 s/lượt | 17–19 s có chấp nhận được? |
| **Guardrail events, fallback metrics** (S13) | Số lần guard chặn và số lần rơi về câu mẫu. | "Fallback rate" hiện gộp LLM lỗi với guard chặn (`backend/app/services/agent_service.py` dòng 89) | |
| **Dashboard / agent runs** (S13) | Trang chỉ số cho bác sĩ; danh sách từng lượt chạy AI. | `GET /doctor/metrics`, `GET /doctor/agent-runs` | |
| **Rule-based execution giảm gọi LLM** (S13) | Ca luật xử lý được thì không gọi LLM. | Red flag dừng trong 2–3 ms, không gọi LLM (`docs/report/latex/chapters/07-danh-gia.tex`) | |
| **Token / token usage** (S13) | Đơn vị độ dài văn bản mà nhà cung cấp LLM tính tiền. | **Chưa đếm** (`IMPROVEMENT_PLAN.md` nhận định 1) | Chi phí bao nhiêu? |
| **Cost per successful task** (S13) | Tổng chi phí chia số tác vụ thành công. | Kế hoạch O1 (`IMPROVEMENT_PLAN.md`) | |
| **Token budget** (S13) | Trần số token đưa vào prompt. | Chưa có; hiện chỉ giữ 8 lượt hội thoại, 800 ký tự/nguồn (`IMPROVEMENT_PLAN.md` nhận định 3) | |
| **Model routing** (S13) | Chọn model rẻ cho việc dễ, model mạnh cho việc khó. | Chưa có | |
| **Cảnh báo lỗi và chi phí** (S13) | Tự báo khi model chết hoặc chi phí vượt ngưỡng. | Chưa có; kế hoạch O3 `/health/llm` (`IMPROVEMENT_PLAN.md`) | |
| **HIS/EMR** (S5) | Hệ thống thông tin bệnh viện / bệnh án điện tử. | Ngoài phạm vi MVP (`docs/00_OVERVIEW.md`) | |
