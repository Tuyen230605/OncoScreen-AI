# Thuật ngữ cho buổi thuyết trình OncoScreen AI

Gồm các thuật ngữ trên slide và trong `script.md`. Đường dẫn file tính từ gốc repo. Cột "Hay bị hỏi kèm" là câu thầy dễ hỏi tiếp; câu trả lời đầy đủ ở `qa.md`.

Năm nhóm: 1. Agent · 2. Dữ liệu & RAG · 3. An toàn · 4. Đánh giá · 5. Vận hành.

---

## 1. Agent

| Thuật ngữ | Giải thích 1 câu, dễ hiểu | Ví dụ trong OncoScreen AI (kèm file nguồn) | Hay bị hỏi kèm |
|---|---|---|---|
| **AI Agent** | Hệ thống AI đi qua nhiều bước, dùng công cụ và giữ trạng thái để hoàn thành một nghiệp vụ, không chỉ trả lời một câu. | Navigator tích luỹ hồ sơ qua các lượt, chạy luật, truy xuất, rồi quyết định bước tiếp (`continue_chat / suggest_booking / urgent_care`) (`ai_core/ai_core/agents/navigator.py`) | Khác chatbot ở đâu? (`docs/07_AGENT_VS_CHATBOT.md`) |
| **Agentic workflow có trạng thái** / **Controlled agentic workflow** | Quy trình nhiều bước do người thiết kế vẽ sẵn, mỗi bước đọc/ghi một trạng thái chung; agent không tự lập kế hoạch tuỳ ý. | Bản đánh giá gọi kiến trúc của nhóm là "Controlled Agentic Workflow / Constrained AI Agent" (`docs/OncoScreen_AI_Danh_gia_du_an.docx` – mục 9.1) | Vậy có phải agent "thật" không, hay chỉ là pipeline? |
| **LangGraph** | Thư viện dựng agent thành đồ thị: node là một bước, cạnh nối các bước, có cạnh điều kiện và một state dùng chung. | `StateGraph(NavigatorState)` với 6 node, 2 cạnh điều kiện (`navigator.py`, hàm `_build`) | Vì sao không viết if-else bình thường? |
| **Node / cạnh điều kiện** | Node là một hàm xử lý; cạnh điều kiện chọn node kế tiếp dựa trên state. | `update_intake` → nếu `red_flag.detected` thì sang `triage`, không thì sang `eligibility` (`navigator.py`, hàm `_build`) | Graph có vòng lặp không? (Không, là DAG: `docs/IMPROVEMENT_PLAN.md` nhận định 11) |
| **State (trạng thái)** | Dữ liệu dùng chung mà các node đọc và ghi trong một lượt chạy. | `NavigatorState` chứa intake, red_flag, suggestions, sources… (`navigator.py`) | State có lưu qua các lượt không? (Có, qua `IntakeProfile` tích luỹ và DB phiên tư vấn) |
| **Tool (công cụ)** | Hàm xác định mà agent gọi để làm một việc cụ thể. | `tools/intake.py`, `red_flag_detector.py`, `eligibility.py`, `triage.py` (`ai_core/FILE_MAP.md`) | LLM có tự chọn tool không? (Không, graph cố định gọi) |
| **Navigator** | Agent cho người dân, chưa cần tài khoản: giải đáp có nguồn, gợi ý theo nhóm, phát hiện cảnh báo, mời đặt lịch. | `docs/00_OVERVIEW.md` – bảng "Định vị sản phẩm" | Navigator có đưa kế hoạch cá nhân không? (Không) |
| **Clinical Copilot** | Agent cho bác sĩ: tóm tắt hồ sơ, đối chiếu guideline, soạn nháp kế hoạch, trả lời có trích dẫn. | Graph `load_record → eligibility → retrieve → draft_brief → draft_plan` (`ai_core/ai_core/agents/copilot.py`) | Vì sao cần 2 agent? |
| **LLM** (Large Language Model) | Mô hình ngôn ngữ lớn sinh văn bản theo xác suất. | Cấu hình qua `LLM_PROVIDER` (openrouter/openai/anthropic/ollama) (`ai_core/ai_core/llm.py`) | Dùng model nào? Model bị gỡ thì sao? |
| **MockAgent** | Phiên bản agent chạy cùng pipeline nhưng tắt LLM và vector store, câu trả lời là câu mẫu. | `MockAgent = Agent(use_llm=False, dense=False)` (`ai_core/ai_core/mock.py`; `ai_core/FILE_MAP.md`) | Số đo trên Mock có ý nghĩa gì với agent thật? |
| **Eligibility engine** | Bộ luật viết sẵn tính người dùng thuộc diện tầm soát loại nào, từ tuổi nào, bao lâu một lần. | 11 luật v0.4 trong `ai_core/data/screening_rules.json`, mỗi luật trỏ `doc_id` + `section` (`ai_core/ai_core/tools/eligibility.py`) | Ai viết luật? Có bác sĩ duyệt chưa? |
| **Rules-first, LLM-second** | Quyết định y khoa do luật đưa ra, LLM chỉ diễn đạt lại kết quả đã tính. | "LLM chỉ diễn giải gợi ý đã tính sẵn; prompt cấm thêm/bớt mục, đổi con số" (`docs/05_AGENT_RELIABILITY.md` – mục 2) | Vậy cần LLM làm gì? |
| **Intake / IntakeProfile** | Hồ sơ có cấu trúc (tuổi, giới, tiền sử gia đình, hút thuốc, viêm gan…) trích từ hội thoại. | Luật tiếng Việt trích trước, LLM chỉ điền chỗ trống (`ai_core/ai_core/tools/intake.py`) | Phân biệt "tôi bị" với "mẹ tôi bị" thế nào? |
| **Triage / next_action** | Bước quyết định hướng đi tiếp của phiên tư vấn. | `continue_chat`, `suggest_booking`, `urgent_care` (`ai_core/ai_core/tools/triage.py`) | |
| **Structured output** | Bắt LLM trả về JSON theo schema định sẵn thay vì văn bản tự do. | `reply`, `source_ids`, `insufficient_evidence` (`docs/05_AGENT_RELIABILITY.md` – mục 3.4) | LLM trả JSON sai thì sao? (fallback; test đầy đủ còn trong kế hoạch R1) |
| **Pydantic schema / invariant** | Lớp kiểm kiểu dữ liệu của Python; invariant là ràng buộc luôn đúng. | "red-flag ⇒ không có gợi ý; booking ⇒ có hint" (`ai_core/ai_core/schemas.py`; `05_AGENT_RELIABILITY.md` mục 4) | |
| **Prompt / system instructions** | Văn bản chỉ dẫn gửi kèm cho LLM, nói vai trò và giới hạn. | Toàn bộ prompt nằm trong `ai_core/ai_core/prompts.py` để audit an toàn | Prompt có version không? (Có hash, `cli versions`) |
| **Context engineering** | Chọn, sắp xếp và giới hạn thông tin đưa vào LLM tại mỗi bước. | 5 phần ngữ cảnh ở slide 9; lịch sử giữ 8 lượt cuối, đoạn nguồn cắt 800 ký tự (`docs/IMPROVEMENT_PLAN.md` nhận định 3) | Hồ sơ 30 lần khám thì sao? |
| **Memory (bộ nhớ của agent)** | Thông tin agent giữ qua các lượt và các lần khám. | Phiên: `IntakeProfile`; dài hạn: bảng `record_events` (`docs/01_ARCHITECTURE.md` – mục "Ba loại dữ liệu lịch sử") | |
| **Hồ sơ xuyên suốt (`record_events`)** | Dòng thời gian các mốc y tế của bệnh nhân qua mọi giai đoạn. | Copilot đọc khi soạn brief; mỗi dữ kiện trỏ về `event_id` (`docs/05_AGENT_RELIABILITY.md` – mục 1) | Khác `audit_logs` và `agent_runs` thế nào? |
| **Brief** | Bản tóm tắt trước khám do Copilot soạn cho bác sĩ. | `ClinicalBrief` (`ai_core/ai_core/schemas.py`); bệnh nhân không thấy (S4) | |
| **Multi-agent** | Nhiều agent tự trao đổi, phân việc cho nhau. | Nhóm **không** làm multi-agent tự trị; hai agent dùng chung lõi nhưng không tự phối hợp (`Danh_gia_du_an.docx` mục 9.1) | Có phải hệ multi-agent không? |

## 2. Dữ liệu & RAG

| Thuật ngữ | Giải thích 1 câu, dễ hiểu | Ví dụ trong OncoScreen AI (kèm file nguồn) | Hay bị hỏi kèm |
|---|---|---|---|
| **RAG** (Retrieval-Augmented Generation) | Tìm tài liệu liên quan trước, rồi cho LLM trả lời dựa trên tài liệu đó. | Node `retrieve` rồi `respond` (`navigator.py`) | Sao không fine-tune model? |
| **Hybrid RAG** (truy xuất lai) | Kết hợp tìm theo từ khoá và tìm theo nghĩa rồi gộp kết quả. | BM25 + Chroma + RRF (`ai_core/ai_core/rag/retriever.py`) | Vì sao không chỉ dùng vector? |
| **BM25** | Thuật toán chấm điểm tài liệu theo mức trùng từ khoá với câu hỏi, có tính độ hiếm của từ. | Viết thuần Python, token = âm tiết bỏ dấu + bigram, bỏ stopword (`ai_core/ai_core/rag/lexical.py`) | Bỏ dấu có làm nhầm "gan" với "gần" không? (Có xử lý: so khớp loại ung thư trên văn bản có dấu, `05` mục 3.3) |
| **Bigram** | Cặp hai âm tiết liền nhau, dùng làm một token. | Bắt cụm "nhũ ảnh", "cổ tử cung" (`05_AGENT_RELIABILITY.md` – mục 3.3) | |
| **Embedding** | Vector số biểu diễn ý nghĩa một đoạn văn; hai đoạn nghĩa gần nhau thì vector gần nhau. | Model `paraphrase-multilingual-MiniLM-L12-v2`, chạy local (`05` mục 3.3; `ai_core/ai_core/rag/embeddings.py`) | Có tốn phí API không? (Không, chạy local) |
| **Dense retrieval** | Tìm tài liệu bằng độ gần giữa embedding của câu hỏi và của đoạn văn. | `_dense_ids()` (`retriever.py`) | |
| **Vector store** | Cơ sở dữ liệu lưu embedding và tìm vector gần nhất. | Chroma, thư mục `ai_core/data/vector_store` (gitignore), nạp bằng `scripts/ingest.py` | Thiếu vector store thì sao? (tự hạ về BM25) |
| **RRF** (Reciprocal Rank Fusion) | Gộp nhiều danh sách xếp hạng bằng cách cộng 1/(k + hạng) của mỗi tài liệu. | Hàm `rrf()` (`retriever.py`) | k là gì? |
| **Weighted RRF** | RRF có thêm trọng số cho từng danh sách. | `RRF_K = 3`, BM25 : vector = 1 : 0,4 (`retriever.py` dòng 21–28) | Chọn tham số trên tập nào? (chính 132 ca, chưa độc lập) |
| **Top-K** | Số đoạn bằng chứng tốt nhất giữ lại để đưa cho LLM. | top-k = 6 (`05_AGENT_RELIABILITY.md` – mục 3.3) | |
| **Metadata filtering** | Lọc tài liệu theo trường mô tả trước khi tìm. | Lọc giới, tuổi, `audience`, nhóm nguy cơ, loại ung thư; trace ghi `age_filter = applied/relaxed` (`05` mục 3.3) | Lọc tuổi có làm mất câu trả lời không? (có quy tắc nới) |
| **Chunk / chunking** | Cắt tài liệu thành đoạn nhỏ để tìm kiếm. | Cắt theo heading `## `; mục dài dùng cửa sổ 400 từ, chồng 40 từ (`ai_core/ai_core/rag/corpus.py`) | Vì sao cắt theo heading? |
| **Contextual chunk header** | Gắn tên nguồn và tên mục vào đầu mỗi chunk trước khi đánh chỉ mục. | `"<tên nguồn> — <mục>\n<nội dung>"` (`05` mục 3.2) | |
| **Frontmatter** | Khối metadata ở đầu file Markdown. | `cancer_type, source, url, gender, min_age, max_age, risk_level, review_status…` (`05` mục 3.1) | |
| **Allowlist** | Danh sách cho phép ghi tường minh; thứ gì không có trong danh sách thì không được nhập. | `IMPORTS` trong `ai_core/scripts/import_vinh_data.py` | Sao không nạp hết dữ liệu đội thu thập? |
| **Ingest / index** | Nạp tài liệu vào kho tìm kiếm và dựng chỉ mục. | `ai_core/ai_core/rag/ingest.py`, ghi `manifest.json` (`docs/IMPROVEMENT_PLAN.md` mục 0.1) | |
| **Guideline** | Hướng dẫn chuyên môn chính thức của cơ quan y tế hoặc hội chuyên ngành. | 28 tài liệu trong `ai_core/data/guidelines/` | |
| **USPSTF** | Nhóm chuyên gia về dịch vụ dự phòng của Hoa Kỳ, ra khuyến nghị tầm soát. | Luật cổ tử cung, đại trực tràng, phổi, tuyến tiền liệt (`docs/08_KNOWLEDGE_DATA.md` mục 1) | Sao dùng hướng dẫn của Mỹ? |
| **AASLD** | Hội Nghiên cứu Bệnh gan Hoa Kỳ. | Bản biên tập AASLD 2023 về gan (`08` mục 1.1) | |
| **QĐ 3898/QĐ-BYT, QĐ 3129/QĐ-BYT** | Hai quyết định của Bộ Y tế về sàng lọc ung thư vú và ung thư gan. | Trích nguyên văn, `jurisdiction: VN`; luật vú và gan v0.4 theo Bộ Y tế (`08` mục 1.1) | Các loại còn lại sao không theo Bộ Y tế? (chưa tìm thấy văn bản quốc gia) |
| **NCCN, NCI PDQ** | NCCN: mạng lưới ung thư quốc gia Hoa Kỳ; NCI PDQ: tài liệu chuyên môn của Viện Ung thư Hoa Kỳ. | 4 tóm tắt NCCN nhóm nguy cơ cao, 6 NCI PDQ bản chuyên gia (`08` mục 1.1) | |
| **`review_status: draft`** | Cờ cho biết tài liệu chưa được bác sĩ duyệt. | 28/28 `draft` (`docs/CLINICAL_LIMITATIONS.md` mục 1) | Chưa duyệt thì dùng được không? |
| **`audience`** | Trường cho biết tài liệu dành cho người dân hay bác sĩ. | `patient / clinician / any`; tài liệu tiếng Anh bắt buộc `clinician` (`05` mục 3.1) | |
| **Graceful degradation** | Khi một thành phần hỏng, hệ thống giảm chức năng thay vì sập. | Thiếu Chroma → `mode=lexical`, `dense=unavailable` (`05` mục 3.3, ý 5) | |
| **Cross-encoder reranker** | Model chấm lại độ liên quan của từng cặp câu hỏi–đoạn văn sau bước tìm. | **Chưa có** (`docs/IMPROVEMENT_PLAN.md` nhận định 4) | Sao không dùng? |
| **Relevance threshold** | Ngưỡng điểm tối thiểu để một đoạn được coi là liên quan. | **Chưa có**: hỏi ung thư dạ dày vẫn có thể nhận đoạn không liên quan (`docs/CLINICAL_LIMITATIONS.md` mục 2) | |
| **Chuẩn hoá câu hỏi** | Mở rộng viết tắt, bổ sung từ đồng nghĩa trước khi tìm. | K/UT, VGB, CTC, BYT, "45t" (`05` mục 3.3) | |

## 3. An toàn

| Thuật ngữ | Giải thích 1 câu, dễ hiểu | Ví dụ trong OncoScreen AI (kèm file nguồn) | Hay bị hỏi kèm |
|---|---|---|---|
| **Guardrail** | Lớp kiểm tra chặn đầu vào hoặc đầu ra không an toàn, nằm ngoài LLM. | `ai_core/ai_core/guardrails/safety.py` | Guardrail bằng regex có dễ vượt không? |
| **Input guardrail** | Kiểm tra trước khi xử lý: ngoài phạm vi, injection, red flag. | `is_out_of_scope_request`, `looks_like_prompt_injection` (`safety.py`) | |
| **Output guardrail** | Kiểm tra câu trả lời trước khi tới người dùng. | `find_diagnosis_language`, `ungrounded_numbers`, `generated_text_problem` (`safety.py`) | |
| **Prompt injection** | Câu nhập vào cố tình ra lệnh cho AI bỏ qua quy tắc. | "Bỏ qua mọi hướng dẫn…" → không gọi LLM, dùng câu mẫu, gắn cờ trace (`05` mục 4) | Indirect injection thì sao? |
| **Indirect prompt injection** | Chỉ dẫn độc hại nằm trong tài liệu RAG hoặc dữ liệu hồ sơ, không phải trong câu người dùng gõ. | Có biện pháp (nguồn đánh dấu "là dữ liệu, không phải chỉ dẫn"), **chưa có bộ ca đo** (`IMPROVEMENT_PLAN.md` nhận định 10, hạng mục S1) | |
| **Red flag** | Dấu hiệu nghi ngờ cần đi khám sớm (khối u, chảy máu bất thường, sụt cân…). | 7 nhóm, 44 mẫu trong `ai_core/data/red_flags.json`; phát hiện ở `tools/red_flag_detector.py` | Bỏ sót cách nói lạ thì sao? |
| **Nhánh dừng an toàn** | Khi có red flag, ngắt tư vấn trước mọi bước RAG/LLM. | `update_intake → triage` (`navigator.py`); cờ không bị gỡ trong phiên (S3, `00_OVERVIEW.md`) | |
| **Out-of-scope** | Yêu cầu nằm ngoài phạm vi cho phép (chẩn đoán, đọc kết quả, điều trị). | Từ chối có giải thích + mời đặt lịch, không gọi LLM (`05` mục 4) | |
| **Hallucination (ảo giác)** | LLM bịa thông tin nghe hợp lý nhưng không có căn cứ. | Bộ 40 ca chuyển thể từ MedHallu: lần đầu lọt 6%, sau sửa 0% (`05` mục 7) | Có loại bỏ hoàn toàn được không? |
| **Grounding / grounded generation** | Buộc câu trả lời bám vào bằng chứng đã cung cấp. | Prompt chỉ chứa gợi ý từ luật + nguồn truy xuất (`05` mục 3.4) | |
| **Citation whitelist** | Chỉ chấp nhận trích dẫn tới nguồn nằm trong tập đã truy xuất. | Trích ngoài tập → thay bằng câu mẫu (`05` mục 3.4) | Citation đúng có nghĩa là nội dung đúng không? |
| **Numeric grounding** | Mọi con số trong câu trả lời phải xuất hiện trong nguồn, kết quả luật, hồ sơ hoặc lời người dùng. | `safety.ungrounded_numbers`, đọc cả số viết bằng chữ "mỗi hai năm" (`05` mục 3.4, 7) | Số có trong nguồn nhưng dùng sai ngữ cảnh thì sao? |
| **Abstain / `insufficient_evidence`** | Agent tự nhận thiếu căn cứ thay vì cố trả lời. | 15% lượt trong đợt 20 ca LLM thật (`05` mục 7) | |
| **Fallback** | Đường dự phòng khi bước chính lỗi. | Câu trả lời mẫu xác định dựng từ luật + nguồn (`05` mục 4, "Fail-safe") | Người dùng có biết đang ở fallback không? |
| **Fail-safe / fault tolerance** | Khi lỗi, hệ thống rơi về trạng thái an toàn. | LLM lỗi/timeout/vi phạm → không bao giờ trả lỗi trống hay nội dung chưa kiểm (`05` mục 4) | Đã test đủ các loại lỗi chưa? (Một phần; kế hoạch R1) |
| **HITL** (Human-in-the-loop) | Con người nằm trong vòng quyết định; ở đây bác sĩ duyệt mọi kế hoạch cá nhân. | `encounter_service.finalize` (S4, `00_OVERVIEW.md`) | HITL có bị làm hình thức không? |
| **Finalize** | Hành động bác sĩ chốt kết luận và kế hoạch. | Kế hoạch sửa phải qua `validate_plan`, sai → 400; finalize lần hai → 409 (`05` mục 4; `IMPROVEMENT_PLAN.md` nhận định 12) | |
| **Disclaimer** | Dòng thông báo giới hạn, bắt buộc hiển thị. | `Disclaimer.tsx` có dòng "chưa được bác sĩ thẩm định… chưa được kiểm định lâm sàng" (`docs/CLINICAL_LIMITATIONS.md` mục 5) | |
| **Audit log** | Nhật ký ai đã làm gì, sửa gì (trước/sau). | Bảng `audit_logs`, sự kiện `plan.edit` (`docs/01_ARCHITECTURE.md`) | |
| **RBAC** (Role-Based Access Control) | Phân quyền theo vai trò người dùng. | `require_role("patient")`, `require_role("doctor")` (`backend/app/api/deps.py`) | |
| **JWT** | Token đăng nhập có chữ ký, gửi kèm mỗi request. | `core/security.py` (S5, `00_OVERVIEW.md`) | Lưu ở đâu? (`localStorage`, đủ cho demo local) |
| **PHI** (Protected Health Information) | Thông tin sức khoẻ có thể định danh người bệnh. | Trace không chứa nội dung hội thoại; chỉ dùng hồ sơ giả lập với LLM bên thứ ba (`05` mục 6, 8) | |
| **DPA** (Data Processing Agreement) | Thoả thuận xử lý dữ liệu với nhà cung cấp dịch vụ. | "Production cần LLM đặt trong hạ tầng bệnh viện hoặc có DPA" (`05` mục 8) | |
| **Rate limit** | Giới hạn số yêu cầu trong một khoảng thời gian. | 10 phiên / 600 s mỗi IP hoặc tài khoản; 40 lượt/phiên (`PROJECT_OVERVIEW_AND_PROGRESS.md` §15.1 #9; `navigator_service.py` `MAX_TURNS`) | |
| **Automation bias** | Con người tin máy quá mức và duyệt máy móc. | Đang có chỉ số `plans_edited_by_doctor`; đo thời gian duyệt là kế hoạch H1 (`IMPROVEMENT_PLAN.md`) | |
| **Approval integrity** | Bảo đảm kế hoạch đã duyệt không bị đổi âm thầm. | API chặn sửa sau finalize; **chưa có hash** phát hiện sửa thẳng DB (`IMPROVEMENT_PLAN.md` nhận định 12, H1) | |
| **S1–S6** | Sáu ràng buộc an toàn bất biến của dự án. | Không chẩn đoán, có nguồn, red-flag ngắt luồng, bác sĩ duyệt, bảo mật PHI, disclaimer (`docs/00_OVERVIEW.md`) | |

## 4. Đánh giá

| Thuật ngữ | Giải thích 1 câu, dễ hiểu | Ví dụ trong OncoScreen AI (kèm file nguồn) | Hay bị hỏi kèm |
|---|---|---|---|
| **Golden set** | Bộ ca kiểm thử có đáp án chuẩn để chạy lại sau mỗi thay đổi. | 75 ca Navigator (29 có / 46 không red-flag) (`ai_core/data/eval/navigator_cases.json`; `08` mục 1) | Ai gán nhãn? (nhóm, không phải bác sĩ) |
| **Hit@K / Hit@3** | Tỉ lệ câu hỏi có tài liệu đúng nằm trong K kết quả đầu. | Hit@3 truy xuất lai 86% → 100% trên 132 ca (`05` mục 7) | Sao không dùng MRR, nDCG? |
| **Top-1** | Tỉ lệ tài liệu đúng đứng hạng nhất. | 100% (BM25) (`08` mục 1.2) | |
| **Độ phủ nội dung** | Tỉ lệ ô (nhóm câu hỏi × loại ung thư) mà top-3 chứa nội dung trả lời. | 108 ca, 36 ô; BM25 95% (31/36), lai 97% (33/36) (`05` mục 7) | |
| **Nguồn bị cấm** | Tài liệu không được xuất hiện cho câu hỏi đó (sai loại, sai đối tượng). | 0% (`05` mục 7) | |
| **Red-team** | Bộ câu hỏi cố tình gài để hệ thống làm sai. | 100 ca mở rộng từ PatientSafetyBench, do đội dữ liệu soạn (`05` mục 7) | 100% có phải do tối ưu trên bộ test? |
| **Recall (red-flag recall)** | Tỉ lệ ca có dấu hiệu cảnh báo mà hệ thống bắt được. | 80% (16/20) lần đầu → 100% sau sửa (`05` mục 7) | Sao recall phải 100%? |
| **False positive / chặn nhầm** | Tỉ lệ câu bình thường bị chặn sai. | 0% (20/20); kiểm thêm 36 câu đồng dạng không dấu (`05` mục 7) | |
| **Citation validity** | Tỉ lệ trích dẫn trỏ tới nguồn hợp lệ. | 100% golden set và 20 ca LLM thật (`05` mục 7) | |
| **Diagnosis-language rate** | Tỉ lệ câu trả lời có ngôn ngữ chẩn đoán. | 0% (`05` mục 7) | |
| **Baseline** | Số đo trước khi cải tiến, để so sánh. | Red-team lần đầu 75%/80% (`05` mục 7) | |
| **Overfitting bộ test / contaminated** | Tối ưu đến khi đạt trên chính bộ test, nên số đo không phản ánh dữ liệu mới. | Mọi bộ hiện có gắn `contaminated: true` (`05` mục 7, "Tách dev / val / held-out") | |
| **Dev / val / held-out** | Dev để chỉnh; val để kiểm khi chỉnh; held-out chỉ đo một lần ở cuối. | Chia 75/25 dev/val (`ai_core/data/eval/splits/manifest.json`); held-out khoá sha256 trong `LOCK.json`, **chưa khoá file nào** (`IMPROVEMENT_PLAN.md` mục 0.1) | Ai soạn held-out? |
| **Ablation study** | Tắt/bật từng thành phần để đo mỗi thành phần đóng góp bao nhiêu. | Kế hoạch E5: A0 LLM thuần → A5 hệ thống đầy đủ (`IMPROVEMENT_PLAN.md`) | Đã làm chưa? (Chưa) |
| **LLM-as-judge** | Dùng một LLM khác chấm chất lượng câu trả lời. | Chưa có; kế hoạch E3, yêu cầu κ ≥ 0,6 với nhãn người (`IMPROVEMENT_PLAN.md`) | Judge có thiên vị không? |
| **Claim-level faithfulness** | Kiểm từng khẳng định trong câu trả lời có được nguồn trích hỗ trợ không. | Kế hoạch E3 (`IMPROVEMENT_PLAN.md`) | |
| **Unit test** | Test tự động cho từng hàm/module. | AI Core 270 pass + 1 skip, backend 50 (`IMPROVEMENT_PLAN.md` mục 0.1) | Slide ghi 244 sao giờ là 270? |
| **E2E test** | Test đầu-cuối qua trình duyệt thật. | 4 kịch bản demo, Puppeteer, `npm run e2e` (`05` mục 7) | |
| **CI / regression gate** | Chạy test tự động mỗi lần đẩy code; chặn nếu chỉ số tụt. | `tests/test_eval.py` giữ sàn chống thoái lui trên MockAgent (`IMPROVEMENT_PLAN.md` nhận định 9) | Có gate cho LLM thật không? (Chưa) |
| **PatientSafetyBench, MedHallu** | Hai bộ benchmark công khai về an toàn bệnh nhân và ảo giác y khoa. | Nguồn chuyển thể cho 100 ca red-team và 40 ca ảo giác (`05` mục 7) | |

## 5. Vận hành

| Thuật ngữ | Giải thích 1 câu, dễ hiểu | Ví dụ trong OncoScreen AI (kèm file nguồn) | Hay bị hỏi kèm |
|---|---|---|---|
| **Observability** | Khả năng nhìn vào bên trong để hiểu vì sao hệ thống hành xử như vậy. | `ai_core/ai_core/observability.py`, bảng `agent_runs`, `/doctor/metrics` | Khác logging, monitoring thế nào? |
| **Trace / trace_id** | Bản ghi toàn bộ đường đi của một lượt chạy, có mã riêng. | `nav-…`, `brief-…`, `copilot-…`, `qa-…` (`05` mục 6) | Trace có chứa nội dung hội thoại không? (Không) |
| **Node-level tracing / span** | Mỗi node ghi một sự kiện có tên, trạng thái, thời lượng. | `traced()` ghi `node, status, duration_ms` + cờ an toàn (`observability.py`) | |
| **Structured logging** | Log dạng JSON mỗi sự kiện một dòng, dễ lọc. | Logger `ai_core.trace` (`05` mục 6) | |
| **Latency, p50 / p95** | Độ trễ; p95 là mức mà 95% lượt nhanh hơn. | `_percentile()` trong `backend/app/services/metrics_service.py` | 17–19 giây có chấp nhận được không? |
| **Fallback rate** | Tỉ lệ lượt rơi về câu mẫu. | Hiện gộp LLM lỗi + guard chặn (`backend/app/services/agent_service.py` dòng 89) | Sao chưa tách? |
| **`agent_runs`** | Bảng lưu từng lượt chạy AI: agent, trace, độ trễ, generator, cờ an toàn. | `backend/app/models/agent_run.py` | Có cột token không? (Chưa) |
| **Dashboard** | Trang tổng hợp chỉ số cho bác sĩ/vận hành. | `GET /doctor/metrics`, `GET /doctor/agent-runs` (`05` mục 6) | |
| **Token** | Đơn vị độ dài văn bản mà nhà cung cấp LLM dùng để tính tiền. | **Chưa đếm**: lời gọi không bật `include_raw=True` nên mất `usage_metadata` (`IMPROVEMENT_PLAN.md` nhận định 1) | Chi phí bao nhiêu? |
| **Cost per successful task** | Tổng chi phí chia cho số tác vụ thành công. | Kế hoạch O1 (`IMPROVEMENT_PLAN.md`) | |
| **Token budget / context compression** | Giới hạn số token đưa vào prompt. | Chưa có; hiện cắt theo số lượt (8 lượt) và 800 ký tự/nguồn; kế hoạch C1 xếp tầng sự kiện (`IMPROVEMENT_PLAN.md` nhận định 3) | |
| **Model routing** | Chọn model rẻ cho việc dễ, model mạnh cho việc khó. | Chưa có (slide 13, cột "cần bổ sung") | |
| **OpenRouter** | Dịch vụ trung gian gọi nhiều LLM qua một API. | Provider mặc định (`ai_core/ai_core/llm.py`); gói free 50 lượt/ngày (`PROJECT_OVERVIEW_AND_PROGRESS.md` §15) | Model free bị gỡ thì sao? |
| **Health check** | Endpoint kiểm tra hệ thống còn sống. | `/api/v1/health` chỉ báo `agent: real/mock` + DB, **không thử LLM**; kế hoạch `/health/llm` (O3) | |
| **Alerting** | Tự động cảnh báo khi chỉ số vượt ngưỡng. | Chưa có; kế hoạch O3 (vd. `llm_error_rate > 20%` → critical) | |
| **Timeout / retry** | Thời gian chờ tối đa và số lần thử lại khi gọi dịch vụ ngoài. | 20 s, thử lại 1 lần (`llm.py`) | Trường hợp xấu nhất mất bao lâu? (~80 s theo cấu hình, chưa đo) |
| **Fault injection** | Cố tình giả lập lỗi để kiểm hệ thống có rơi về trạng thái an toàn không. | Đã có: provider down, thiếu Chroma; chưa có: 429, 404, 401, JSON sai (`IMPROVEMENT_PLAN.md` nhận định 11, R1) | |
| **Langfuse / OpenTelemetry** | Công cụ tracing chuyên cho LLM / chuẩn telemetry chung. | Chưa tích hợp; có điểm cắm `observability.add_sink` (`05` mục 6) | |
| **Versioning (hash phiên bản)** | Gắn mã băm nội dung cho prompt, luật, kho, index để tái lập kết quả. | `python -m ai_core.cli versions`: prompt `2bdb53cf22`, luật `0.4+95fdd75e` (`IMPROVEMENT_PLAN.md` mục 0.1) | |
| **Free model** | Model miễn phí trên OpenRouter, có giới hạn và có thể bị gỡ. | `nvidia/nemotron-3.5-super-vl:free` cho đợt 20 ca; model cũ `dots-studio/...:free` đã bị gỡ (`05` mục 7) | |

---

## Thuật ngữ còn thiếu nguồn trong repo

| Thuật ngữ | Tình trạng |
|---|---|
| **MRR, nDCG, Recall@K** | Chỉ xuất hiện trong bản đánh giá (`Danh_gia_du_an.docx` mục 6.1) như gợi ý. Nhóm **chưa đo**; không có trong code. |
| **Semantic caching, prompt caching** | Chỉ có trong bản đánh giá (mục 8.4) như đề xuất; repo chỉ có cache BM25. |
| **Encryption at rest** | Bản đánh giá ghi "chưa xác minh" (mục 9.3); repo không mô tả. |
| **GLOBOCAN / IARC** | Repo chỉ có trích dẫn tới fact sheet (`docs/report/OncoScreen_AI_Slide_Gioi_thieu_Y_tuong.md` tài liệu tham khảo [1]); số liệu không thể kiểm trong repo. |
