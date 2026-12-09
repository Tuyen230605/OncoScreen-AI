# Script thuyết trình giữa kỳ: OncoScreen AI (Nhóm 15)

- Slide: `docs/OncoScreen_AI_Giua_ky_18_slide.pptx.pdf`. Tên file ghi "18 slide" nhưng bản PDF có **14 slide**. Script viết theo 14 slide này.
- Thời lượng: 30 phút, gồm hỏi đáp. Phần trình bày **1.170 giây (19 phút 30 giây)**, còn **khoảng 10 phút 30 giây** cho hỏi đáp.
- Người nói: thầy gọi ngẫu nhiên, nên **cả hai người phải nói được mọi slide**. Cột "người nói" chỉ là phân công đề xuất khi được tự chia:
  **A** nói slide 1–7 (bài toán → kiến trúc), **B** nói slide 8–14 (dữ liệu → đánh giá → kết luận). Thầy gọi người kia giữa chừng thì người đó nói tiếp từ slide đang chiếu.
- Quy ước: `[Bổ sung]` là nội dung **không có trên slide**, luôn kèm nguồn trong repo. Thuật ngữ in **đậm** ở lần xuất hiện đầu và được giải thích ngay trong câu. Giải thích chi tiết hơn ở `glossary.md`.
- Mục "⚠ Nói cho đúng" ở một số slide: chỗ slide lệch hoặc dễ gây hiểu sai so với repo. Không sửa slide, chỉ nói theo hướng dẫn.

---

## Phần 0. Đối chiếu slide với repo

Trạng thái repo lúc đối chiếu: nhánh `feature/plan-execution-nov`, commit `2c709d2` (10/12/2026). Các số đếm được chạy lại trực tiếp: 28 tài liệu, 253 chunk (`ai_core.rag.corpus.load_docs/load_chunks`), 11 luật v0.4, 132 ca truy xuất, 44 ca guardrail, 100 ca red-team, 40 ca ảo giác, 75 ca golden set, `pytest --collect-only`: AI Core 271 test, backend 50 test.

| Slide | Nội dung trên slide | Nội dung trong repo | Kết luận |
|---|---|---|---|
| 1 | Nhóm 15; 3 thành viên; GVHD | Repo không ghi số nhóm. `docs/00_OVERVIEW.md` – mục "Thành viên & phân công" chỉ ghi Tuyền (AI Core), 2 dòng còn "(điền tên)" | Không tìm thấy (thông tin hành chính, không cần kiểm) |
| 1 | Tên file "18 slide" | PDF có 14 trang | Lệch (chỉ tên file) |
| 2 | 180.480 ca mắc mới, 120.184 ca tử vong năm 2022, 16% nguy cơ mắc trước 75 tuổi; nguồn GLOBOCAN 2022 | `docs/report/OncoScreen_AI_Slide_Gioi_thieu_Y_tuong.md` dòng 102–103 và tài liệu tham khảo [1] (IARC GLOBOCAN 2022 Viet Nam fact sheet) | Khớp với repo (số gốc là nguồn bên ngoài, nhóm không tự đo) |
| 2 | Khó khăn của người dân và bác sĩ | `docs/00_OVERVIEW.md` – mục "Bối cảnh & vấn đề" | Khớp |
| 3 | Bảng 7 phương pháp × 7 tiêu chí (Có / Một phần / Không) | Các phương pháp và ưu/nhược có ở `docs/report/latex/chapters/02-tong-quan.tex` (dòng 17–22) và `OncoScreen_AI_Slide_Gioi_thieu_Y_tuong.md` (dòng 175–208). **Lưới chấm Có/Một phần/Không không có trong repo** | Một phần khớp; lưới chấm là nhận định của nhóm, không tìm thấy nguồn |
| 3 | OncoScreen "Kiểm chứng: Chưa" | `docs/CLINICAL_LIMITATIONS.md`: chưa kiểm định lâm sàng | Khớp |
| 4 | Mục tiêu: Agentic workflow có trạng thái, Hybrid RAG, Rules-first, guardrails, HITL, benchmark, tracing, đo chi phí | Đều có trong `docs/05_AGENT_RELIABILITY.md`, trừ **đo chi phí**: chưa có (`docs/IMPROVEMENT_PLAN.md` – nhận định 1: "Đúng", chưa có token/cost tracking) | Khớp, với điều kiện nói "đo chi phí" là **mục tiêu** (slide 13 đã ghi "cần bổ sung") |
| 5 | Phạm vi và giới hạn từng bài toán | `docs/00_OVERVIEW.md` – mục "Phạm vi"; `docs/CLINICAL_LIMITATIONS.md` | Khớp |
| 6 | Hành trình 4 giai đoạn | `docs/00_OVERVIEW.md` – mục "Hành trình 4 giai đoạn" | Khớp |
| 7 | Input guard → State & rules → Retrieval → LLM → Output guard; nhánh dừng an toàn; nhánh fallback | Graph thật: `input_guard → update_intake ─(red-flag)→ triage` / `→ eligibility → [retrieve] → respond → triage` (`ai_core/ai_core/agents/navigator.py`, hàm `_build`). Red-flag được tính ở node `update_intake`, không phải `input_guard`; output guard chạy bên trong node `respond`; slide không vẽ node `triage` | Khớp về ý; khác chi tiết tên node (xem "Nói cho đúng" ở slide 7) |
| 8 | 28 tài liệu, 253 chunks, 11 rules | Chạy lại: 28 / 253 / 11 (v0.4) | Khớp |
| 8 | Nguồn: WHO, USPSTF, AASLD | Ngoài 3 nguồn này còn 2 văn bản **Bộ Y tế** (QĐ 3898/QĐ-BYT vú, QĐ 3129/QĐ-BYT gan), NCI, NCCN (`docs/08_KNOWLEDGE_DATA.md` – mục 1.1) | Khớp nhưng thiếu: nên nói thêm Bộ Y tế |
| 8 | 28/28 draft, chưa bác sĩ thẩm định | `grep review_status`: 28/28 `draft` | Khớp |
| 9 | BM25 + Dense → Weighted RRF → Top-K | `ai_core/ai_core/rag/retriever.py`: `RRF_K = 3`, `DENSE_WEIGHT = 0.4`; top-k = 6 (`05_AGENT_RELIABILITY.md` §3.3) | Khớp |
| 9 | Hit@3: 86% → 100% (132 ca) | 86% là **truy xuất lai với RRF mặc định** (k=60, trọng số 1:1); 100% sau khi đổi sang RRF có trọng số. **BM25 đứng riêng vốn đã 100%** (`retriever.py` dòng 21–26; `05_AGENT_RELIABILITY.md` §7) | Khớp số, nhưng dễ hiểu sai "baseline" (xem slide 9) |
| 9 | "Cải tiến đo trên bộ ca dùng để tối ưu" | `05_AGENT_RELIABILITY.md` §7: "Tham số chọn trên chính 132 ca này" | Khớp |
| 10 | 4 lớp phòng thủ | `05_AGENT_RELIABILITY.md` §4; `ai_core/ai_core/guardrails/safety.py` | Khớp |
| 11 | AI draft → review → approval → patient plan; audit; RBAC; trace không chứa hội thoại | `05_AGENT_RELIABILITY.md` §5, §6, §8; `backend/app/api/deps.py` (`require_role`); `ai_core/ai_core/observability.py` (docstring) | Khớp |
| 12 | 244 AI Core unit tests | 244 pass + 1 skip là snapshot 10/12 **trước M1** (`PROJECT_OVERVIEW_AND_PROGRESS.md` §17). Sau M1: **270 pass + 1 skip** (`IMPROVEMENT_PLAN.md` mục 0.1; `pytest --collect-only` = 271) | **Lệch** (số cũ, đã tăng) |
| 12 | 132 retrieval cases, 100 red-team cases | Đếm lại: 132 và 100 | Khớp |
| 12 | Chặn yêu cầu nguy hiểm 75% → 100%; red-flag recall 80% → 100% | `05_AGENT_RELIABILITY.md` §7: lần đo đầu 75% và 80% (16/20), sau khi sửa 100%; **đo trên chính tập đã dùng để sửa** | Khớp số; slide 12 không ghi giới hạn này → phải nói |
| 12 | LLM thật 20 ca: 80% dùng được, 15% từ chối, 5% guard loại, 17–19 s | `05_AGENT_RELIABILITY.md` §7 và `report/latex/chapters/07-danh-gia.tex` bảng `tab:llm-nemotron` | Khớp |
| 13 | Đã có: trace ID, node tracing, log, p50/p95, guardrail/fallback metrics, dashboard | `05_AGENT_RELIABILITY.md` §6; `backend/app/services/metrics_service.py` | Khớp; lưu ý "fallback rate" gộp LLM lỗi với guard chặn (`agent_service.py` dòng 89) |
| 13 | Cần bổ sung: token, cost, budget, routing, cảnh báo | `IMPROVEMENT_PLAN.md` nhận định 1–3, hạng mục O1, O3, C1 | Khớp |
| 13 | Công thức chi phí LLM | `docs/OncoScreen_AI_Danh_gia_du_an.docx` mục 8.1 | Khớp |
| 14 | Rules-first · Hybrid RAG · Guardrails · HITL | Toàn bộ docs | Khớp |

**Chỗ docs trong repo mâu thuẫn nhau** (dùng tài liệu mới hơn):

| Chỗ cũ | Nội dung cũ | Tài liệu mới hơn |
|---|---|---|
| `docs/07_AGENT_VS_CHATBOT.md` – mục "Giới hạn hiện tại" | 8 guideline, chưa có Bộ Y tế, eval 40 ca | `08_KNOWLEDGE_DATA.md` (29/11, sửa 10/12): 28 tài liệu, có Bộ Y tế cho vú và gan; golden set 75 ca |
| `PROJECT_OVERVIEW_AND_PROGRESS.md` §1–§14 | 136 test, 8 guideline, 40 ca | Bản chốt 04/11, giữ nguyên có chủ đích; số mới ở §17 |
| `PROJECT_OVERVIEW_AND_PROGRESS.md` §7.2 | Model `nvidia/nemotron-3-super-120b-a12b:free` | Đợt chạy thật 29/11 dùng `nvidia/nemotron-3.5-super-vl:free` (`05_AGENT_RELIABILITY.md` §7) |
| `05_AGENT_RELIABILITY.md` §7 (dòng unit test) | 244 test AI Core | `IMPROVEMENT_PLAN.md` mục 0.1 (sau M1): 270 pass + 1 skip |

---

## Bảng thời gian

| Slide | Tiêu đề | Người nói (đề xuất) | Thời gian (giây) |
|---|---|---|---|
| 1 | OncoScreen AI | A | 40 |
| 2 | Khoảng trống trong hành trình tầm soát ung thư | A | 90 |
| 3 | OncoScreen AI đặt cạnh các phương pháp hiện có | A | 80 |
| 4 | Xây dựng Agent tầm soát có kiểm soát | A | 70 |
| 5 | Phạm vi hiện tại của OncoScreen AI | A | 75 |
| 6 | Một hành trình tầm soát, bốn giai đoạn | A | 80 |
| 7 | Kiến trúc và điều phối với LangGraph | A | 110 |
| 8 | Kho tri thức y khoa có kiểm soát | B | 90 |
| 9 | Hybrid RAG và ngữ cảnh có cấu trúc | B | 110 |
| 10 | Phòng thủ nhiều lớp, không chỉ dùng prompt | B | 90 |
| 11 | AI soạn nháp, bác sĩ quyết định | B | 80 |
| 12 | Đánh giá chất lượng bằng thực nghiệm | B | 130 |
| 13 | Quan sát Agent và kiểm soát chi phí | B | 80 |
| 14 | Kết luận, Q&A | B | 45 |
| | **Tổng trình bày** | | **1.170 giây = 19 phút 30 giây** |
| | Hỏi đáp | cả hai | ~630 giây = 10 phút 30 giây |
| | **Tổng** | | **30 phút** |

---

## Slide 1 – OncoScreen AI – A – 40 giây

**Lời nói:**

Em chào thầy và các bạn. Nhóm em là nhóm 15, gồm ba thành viên là Tuyền, Vinh và Thành. Hôm nay nhóm em trình bày đề tài OncoScreen AI, một trợ lý hành trình **tầm soát ung thư**, tức là khám sàng lọc ở người chưa có triệu chứng để phát hiện bệnh sớm.

Có một điều nhóm em muốn nói ngay từ đầu: hệ thống **không chẩn đoán ung thư**. Nó giúp người dân biết nên tầm soát gì, khi nào. Nó giúp bác sĩ chuẩn bị trước buổi khám. Còn mọi kế hoạch cá nhân đều phải do bác sĩ duyệt.

[Bổ sung] Đây là prototype của học phần, chưa được kiểm định lâm sàng, toàn bộ tài liệu y khoa trong hệ thống vẫn ở trạng thái bản nháp. (Nguồn: README.md – khối cảnh báo "Prototype học phần, chưa được kiểm định lâm sàng")

**Câu chuyển:** Trước khi nói hệ thống làm gì, em xin nói vì sao nhóm chọn bài toán này.

---

## Slide 2 – Khoảng trống trong hành trình tầm soát ung thư – A – 90 giây

**Lời nói:**

Theo số liệu GLOBOCAN 2022 của Cơ quan Nghiên cứu Ung thư Quốc tế, năm 2022 Việt Nam có hơn 180 nghìn ca ung thư mới và hơn 120 nghìn ca tử vong. Con số 16% nghĩa là cứ khoảng 6 người thì có một người có nguy cơ mắc ung thư trước 75 tuổi. Đây là gánh nặng rất lớn.

[Bổ sung] Điều nhóm em chú ý là nhiều loại ung thư phổ biến như vú, cổ tử cung, đại trực tràng đã có khuyến nghị tầm soát rõ ràng trong các hướng dẫn quốc tế. Vậy khoảng trống không nằm ở chỗ thiếu phương pháp, mà ở chỗ người dân chưa được dẫn tới đúng phương pháp vào đúng thời điểm. (Nguồn: docs/report/latex/chapters/01-gioi-thieu.tex – đoạn mở đầu)

Nhìn từ phía người dân: họ không biết mình nên tầm soát loại nào, bắt đầu từ tuổi nào. Thông tin trên mạng thì nhiều nhưng phân tán, khó biết cái nào đáng tin. Và sau khi khám xong thì cũng không có ai nhắc lịch lần sau.

Nhìn từ phía bác sĩ: bác sĩ thường bắt đầu buổi khám với rất ít thông tin về người bệnh. Bác sĩ phải tự tổng hợp hồ sơ, tự tra guideline, tức là hướng dẫn chuyên môn chính thức. Việc theo dõi bệnh nhân quay lại tái tầm soát cũng khó.

Nên nhóm em phát biểu bài toán là: kết nối ba thứ, thông tin có căn cứ, việc điều hướng người dân, và quyết định của bác sĩ.

**Câu chuyển:** Bài toán này đã có nhiều cách giải. Nhóm em đặt mình cạnh các cách đó để thấy chỗ còn trống.

---

## Slide 3 – OncoScreen AI đặt cạnh các phương pháp hiện có – A – 80 giây

**Lời nói:**

Bảng này so sánh sáu cách người dân đang dùng, theo bảy tiêu chí: dễ tiếp cận, có theo nhóm nguy cơ không, có nguồn không, có cảnh báo không, có bác sĩ duyệt không, có nhắc lịch không, và đã được kiểm chứng chưa.

Mỗi cách có điểm mạnh riêng. Tự tra Internet và chatbot AI tổng quát thì rất dễ tiếp cận, nhưng không có bác sĩ duyệt và không nhắc lịch. Gói khám định kỳ thì có bác sĩ, nhưng ít cá nhân hóa theo nguy cơ.

[Bổ sung] Dòng có nhiều chữ "Có" nhất là điều hướng viên, tức là nhân viên y tế đồng hành cùng bệnh nhân. Cách này đã có bằng chứng giúp tăng tỉ lệ tầm soát, nhưng tốn nhân lực và khó mở rộng. (Nguồn: docs/report/latex/chapters/02-tong-quan.tex – bảng so sánh phương pháp, dòng "Điều hướng viên bệnh nhân")

Dòng cuối là OncoScreen AI, nhưng nhóm em ghi rõ đây là **mục tiêu thiết kế**. Ở cột "Kiểm chứng", nhóm em tự ghi "Chưa", vì hệ thống chưa được kiểm định lâm sàng. Bảng này so sánh khả năng thiết kế, không so sánh hiệu quả điều trị.

Giá trị nhóm em kỳ vọng là nối các khâu rời rạc này thành một hành trình có bác sĩ giám sát.

**⚠ Nói cho đúng:** lưới "Có / Một phần / Không" là nhận định của nhóm, repo không có bảng chấm này. Nếu thầy hỏi căn cứ, trả lời: nhóm dựa trên ưu/nhược điểm từng phương pháp ở chương 2 báo cáo, không phải khảo sát định lượng.

**Câu chuyển:** Từ chỗ trống đó, nhóm em đặt ra mục tiêu cụ thể.

---

## Slide 4 – Xây dựng Agent tầm soát có kiểm soát – A – 70 giây

**Lời nói:**

Nhóm em xây một **Agent**, tức là hệ thống AI không chỉ trả lời một câu, mà đi qua nhiều bước, dùng công cụ, giữ trạng thái để hoàn thành một nghiệp vụ. Mục tiêu chỉ ở mức prototype, chạy trên dữ liệu giả lập.

Về nghiệp vụ có bốn việc: giải đáp kiến thức có nguồn, gợi ý tầm soát theo nhóm nguy cơ, giúp bác sĩ tổng hợp hồ sơ, và soạn nháp kế hoạch để bác sĩ duyệt rồi theo dõi.

Về kỹ thuật cũng có bốn hướng. Một là **agentic workflow có trạng thái**: quy trình nhiều bước mà mỗi bước đọc và ghi vào một trạng thái chung. Hai là **Hybrid RAG**: tìm tài liệu bằng cả từ khóa lẫn ngữ nghĩa rồi đưa cho mô hình ngôn ngữ. Ba là **Rules-first**: quyết định y khoa do luật viết sẵn đưa ra, LLM chỉ diễn đạt. Đi kèm là **guardrail**, các lớp chặn đầu vào và đầu ra, và **HITL**, tức là con người, ở đây là bác sĩ, nằm trong vòng quyết định. Bốn là đo lường: benchmark, tracing, và chi phí.

Tiêu chí thành công gói trong bốn ý: đúng luật, nguồn hợp lệ, không tự chẩn đoán, bác sĩ duyệt.

**⚠ Nói cho đúng:** "đo chi phí" mới là mục tiêu, chưa làm. Nói rõ điều này ở đây hoặc chờ slide 13. (Nguồn: docs/IMPROVEMENT_PLAN.md – mục 1, nhận định 1)

**Câu chuyển:** Mục tiêu là vậy, còn hiện tại làm được tới đâu thì em trình bày ở slide sau.

---

## Slide 5 – Phạm vi hiện tại của OncoScreen AI – A – 75 giây

**Lời nói:**

Câu quan trọng nhất của slide này là: đã triển khai chức năng không có nghĩa là đã chứng minh hiệu quả lâm sàng.

Hỏi đáp có nguồn và gợi ý theo nhóm đã chạy được, nhưng dựa trên bộ luật và kho tri thức còn ở dạng nháp. [Bổ sung] Hệ thống đang hỗ trợ sáu loại ung thư: vú, cổ tử cung, đại trực tràng, gan, phổi và tuyến tiền liệt. (Nguồn: docs/00_OVERVIEW.md – mục "Bối cảnh & vấn đề")

Tổng hợp hồ sơ và soạn kế hoạch thì AI làm được, nhưng bác sĩ là người kiểm tra và phê duyệt. Nhận diện dấu hiệu cảnh báo chạy theo danh sách mẫu, nên không bao quát được mọi cách diễn đạt. [Bổ sung] Danh sách hiện có 7 nhóm với 44 mẫu. (Nguồn: docs/08_KNOWLEDGE_DATA.md – mục 1, dòng `red_flags.json`)

Đặt lịch và nhắc tái tầm soát hiện chỉ nằm trong ứng dụng, chưa gửi SMS hay Zalo thật. Tích hợp **HIS/EMR**, tức là hệ thống thông tin bệnh viện và bệnh án điện tử, thì cần thí điểm và kiểm định, chưa làm.

Còn chẩn đoán, đọc kết quả xét nghiệm, tư vấn điều trị thì nhóm em cố ý **không làm**, kể cả ở phía bác sĩ.

**Câu chuyển:** Bây giờ em đi theo đúng hành trình của một người dùng.

---

## Slide 6 – Một hành trình tầm soát, bốn giai đoạn – A – 80 giây

**Lời nói:**

Hành trình có bốn giai đoạn, và thông tin đi theo người bệnh từ lần hỏi đầu tiên tới lần khám tiếp theo.

[Bổ sung] Hệ thống có hai agent dùng chung một lõi tri thức: **Navigator** nói chuyện với người dân, và **Clinical Copilot** hỗ trợ bác sĩ. (Nguồn: docs/00_OVERVIEW.md – mục "Định vị sản phẩm")

Giai đoạn một, Tìm hiểu: người dân chưa cần tài khoản, hỏi Navigator. [Bổ sung] Ví dụ: "Tôi là nữ 45 tuổi, mẹ tôi bị ung thư vú, nên tầm soát gì?". Hệ thống trả gợi ý theo nhóm, có nguồn, và mời tạo tài khoản để đặt lịch. (Nguồn: README.md – mục "Thử hành trình (demo)", bước 1) Nếu người dùng kể một triệu chứng đáng lo, hệ thống nhận diện cảnh báo và khuyên đi khám sớm.

Giai đoạn hai, Kết nối: người dùng tạo tài khoản, hồ sơ được điền sẵn từ cuộc trò chuyện, rồi đặt lịch. [Bổ sung] Ca có dấu hiệu cảnh báo được đặt lịch ưu tiên, đứng đầu hàng chờ của bác sĩ. (Nguồn: docs/00_OVERVIEW.md – sơ đồ "Hành trình 4 giai đoạn")

Giai đoạn ba, Khám: bác sĩ đọc bản tóm tắt do Copilot soạn, hỏi thêm Copilot, rồi sửa và duyệt kế hoạch.

Giai đoạn bốn, Theo dõi: bệnh nhân chỉ thấy kế hoạch đã duyệt, được nhắc lịch tái tầm soát, và hồ sơ được cập nhật.

Xuyên suốt là một hồ sơ ghi lại mọi mốc. [Bổ sung] Trong code đó là bảng `record_events`, Copilot đọc bảng này ở lần khám sau. (Nguồn: docs/01_ARCHITECTURE.md – mục "Ba loại dữ liệu lịch sử tách biệt có chủ đích")

**Câu chuyển:** Bên trong mỗi lượt trả lời, agent được điều phối thế nào thì em trình bày ở phần kiến trúc.

---

## Slide 7 – Kiến trúc và điều phối với LangGraph – A – 110 giây

**Lời nói:**

Nhóm em dùng **LangGraph**, một thư viện dựng agent thành đồ thị: mỗi bước là một node, các node nối bằng cạnh, và cùng đọc ghi một trạng thái chung. Điểm hay là các nhánh an toàn được vẽ ra tường minh trong đồ thị, chứ không nằm ẩn trong prompt.

Một lượt của Navigator đi qua năm bước. Bước một, input guard: kiểm tra câu hỏi có ngoài phạm vi không, có phải **prompt injection** không, tức là câu cố tình ra lệnh cho AI bỏ qua quy tắc, và có dấu hiệu cảnh báo không. Bước hai, cập nhật hồ sơ và chạy **eligibility engine**, bộ luật tính xem người này thuộc diện tầm soát loại nào. Bước ba, truy xuất guideline liên quan. Bước bốn, LLM diễn đạt câu trả lời dựa trên ngữ cảnh đó. Bước năm, output guard kiểm tra schema, nguồn và con số.

Có hai nhánh đặc biệt. Nhánh dừng an toàn: phát hiện **red flag**, tức là dấu hiệu nghi ngờ như sờ thấy khối u, thì dừng tư vấn và hướng đi khám. [Bổ sung] Nhánh này chạy trước mọi bước truy xuất và LLM, có test xác nhận node truy xuất và node trả lời không chạy. (Nguồn: docs/05_AGENT_RELIABILITY.md – mục 1) Nhánh **fallback**: khi thiếu căn cứ hoặc LLM lỗi, hệ thống trả câu trả lời mẫu dựng từ luật và nguồn, không bao giờ trả lỗi trống. [Bổ sung] Mỗi lời gọi LLM có thời gian chờ 20 giây và thử lại 1 lần. (Nguồn: ai_core/ai_core/llm.py – hằng `LLM_TIMEOUT_SECONDS`, `LLM_MAX_RETRIES`)

[Bổ sung] Copilot của bác sĩ là một đồ thị khác: đọc hồ sơ, chạy luật, truy xuất, soạn tóm tắt, rồi soạn nháp kế hoạch. (Nguồn: docs/05_AGENT_RELIABILITY.md – mục 1, bảng Graph) Ngoài ra có **MockAgent**: cùng pipeline nhưng tắt LLM, để chạy test và demo không cần API key. (Nguồn: docs/05_AGENT_RELIABILITY.md – mục 1)

**⚠ Nói cho đúng:** slide vẽ 5 khối cho dễ hiểu. Trong code, node thật là `input_guard → update_intake → eligibility → retrieve → respond → triage`. Red-flag được tính ở `update_intake` (ngay sau input guard), output guard nằm trong `respond`, và có thêm node `triage` quyết định bước tiếp (`continue_chat`, `suggest_booking`, `urgent_care`). Nếu thầy hỏi, nói theo tên node thật. (Nguồn: ai_core/ai_core/agents/navigator.py, hàm `_build`)

**Câu chuyển:** Agent chỉ đáng tin khi kho tri thức phía sau nó đáng tin. Phần dữ liệu xin mời bạn [B] trình bày.

---

## Slide 8 – Kho tri thức y khoa có kiểm soát – B – 90 giây

**Lời nói:**

Kho tri thức hiện có 28 tài liệu, được cắt thành 253 **chunk**, tức là các đoạn nhỏ để tìm kiếm, và 11 luật tầm soát.

Quy trình có bốn bước. Bước một là nguồn: nhóm em chỉ lấy nguồn chính thống như WHO, **USPSTF**, là nhóm chuyên gia về dịch vụ dự phòng của Hoa Kỳ, và **AASLD**, hội gan mật Hoa Kỳ. [Bổ sung] Kho còn có hai văn bản của Bộ Y tế được trích nguyên văn: Quyết định 3898 về sàng lọc ung thư vú và Quyết định 3129 về ung thư gan. Luật tầm soát vú và gan ưu tiên theo Bộ Y tế. (Nguồn: docs/08_KNOWLEDGE_DATA.md – mục 1.1 và bảng mục 1, dòng `screening_rules.json`)

Bước hai là chuẩn hóa: mỗi tài liệu viết thành Markdown kèm **metadata**, tức là các trường mô tả như loại ung thư, giới, độ tuổi, nguồn. [Bổ sung] Thiếu metadata bắt buộc thì bị từ chối khi nạp. (Nguồn: docs/05_AGENT_RELIABILITY.md – mục 3.1)

Bước ba là kiểm tra: dữ liệu ngoài chỉ được nhập qua **allowlist**, danh sách cho phép ghi tường minh từng file. [Bổ sung] Mỗi luật phải trỏ tới đúng một mục guideline; trỏ sai thì hệ thống báo lỗi ngay khi khởi động. (Nguồn: docs/05_AGENT_RELIABILITY.md – mục 2)

Bước bốn là đánh chỉ mục: cắt chunk, tạo **embedding**, tức là vector số biểu diễn ý nghĩa đoạn văn, và chỉ mục **BM25** cho tìm theo từ khóa.

[Bổ sung] Nhóm em không mặc định "càng nhiều dữ liệu càng tốt". Khi thử nạp chung bộ 25 tài liệu mới do đội dữ liệu thu thập, Hit@3 giảm từ 100% xuống 86%, nên nhóm em không nạp. (Nguồn: docs/08_KNOWLEDGE_DATA.md – mục 2, dòng `guidelines/*.md`)

Giới hạn lớn nhất ghi ngay trên slide: cả 28 tài liệu vẫn là bản nháp, chưa có bác sĩ nào thẩm định.

**Câu chuyển:** Có kho rồi, câu hỏi tiếp theo là tìm đúng đoạn cần thiết và đưa cho LLM như thế nào.

---

## Slide 9 – Hybrid RAG và ngữ cảnh có cấu trúc – B – 110 giây

**Lời nói:**

**RAG** là cách cho LLM trả lời dựa trên tài liệu được tìm ra, thay vì dựa vào trí nhớ của mô hình.

Pipeline bên trái bắt đầu bằng lọc metadata: ví dụ người hỏi là nam thì bỏ tài liệu chỉ dành cho nữ. Sau đó tìm song song hai cách. BM25 tìm theo từ khóa, mạnh với tên thuốc, tên văn bản, chữ viết tắt. **Dense retrieval** tìm theo nghĩa bằng embedding, mạnh khi người dùng diễn đạt khác tài liệu. Hai danh sách được gộp bằng **RRF**, Reciprocal Rank Fusion, cách cộng điểm theo thứ hạng của mỗi danh sách. Cuối cùng lấy Top-K đoạn làm bằng chứng.

[Bổ sung] Tiếng Việt có nhiều người gõ không dấu và viết tắt, nên BM25 của nhóm em tách âm tiết đã bỏ dấu và ghép cặp hai âm tiết, để bắt được các cụm như "nhũ ảnh", "cổ tử cung". (Nguồn: docs/05_AGENT_RELIABILITY.md – mục 3.3, ý 2)

Về con số **Hit@3**, tức là tỉ lệ câu hỏi có tài liệu đúng nằm trong ba kết quả đầu: trên 132 ca, con số tăng từ 86% lên 100%. Em xin nói rõ 86% là gì. Đó là khi gộp hai cách tìm bằng RRF với tham số mặc định. [Bổ sung] Khi đó, các tài liệu Bộ Y tế và NCCN mà chỉ BM25 tìm ra bị đẩy khỏi top 3. Nhóm em đổi sang RRF có trọng số, k bằng 3, trọng số BM25 so với vector là 1 so với 0,4, thì Hit@3 về 100% và độ phủ nội dung tăng từ 92% lên 97%. (Nguồn: ai_core/ai_core/rag/retriever.py – chú thích trên `RRF_K`, `DENSE_WEIGHT`; docs/05_AGENT_RELIABILITY.md – mục 7)

Và như dòng cuối slide, các tham số này được chọn trên chính 132 ca đó, nên cần một tập độc lập để đo lại.

Bên phải là phần **context engineering**, tức là chọn và sắp xếp thông tin đưa vào LLM. Ngữ cảnh gồm năm phần: chỉ dẫn hệ thống và phạm vi, trạng thái bệnh nhân, kết quả của bộ luật, các đoạn guideline tìm được, và schema đầu ra cùng ràng buộc trích dẫn. [Bổ sung] Các đoạn nguồn được đánh dấu "là dữ liệu, không phải chỉ dẫn", để giảm rủi ro chỉ dẫn độc hại nằm trong tài liệu. (Nguồn: docs/05_AGENT_RELIABILITY.md – mục 3.4)

**⚠ Nói cho đúng:** không nói "hệ thống ban đầu chỉ đạt 86%". BM25 đứng riêng đã đạt 100%; 86% là lỗi do gộp với tham số mặc định, và cải tiến là sửa cách gộp. Nếu thầy hỏi "vậy dense có ích gì", trả lời: độ phủ nội dung với truy xuất lai là 97% (33/36 ô), BM25 riêng là 95% (31/36 ô). (Nguồn: docs/05_AGENT_RELIABILITY.md – mục 7)

**Câu chuyển:** Có bằng chứng tốt chưa đủ. Phần tiếp theo là cách nhóm em giữ cho agent không vượt rào.

---

## Slide 10 – Phòng thủ nhiều lớp, không chỉ dùng prompt – B – 90 giây

**Lời nói:**

Nguyên tắc của slide này là: luật quyết định nghiệp vụ, LLM chỉ diễn đạt trên bằng chứng. Nhóm em không dựa vào một câu "hãy an toàn" trong prompt, mà dựng bốn lớp.

Lớp một, input guardrail: chặn câu hỏi ngoài phạm vi, chặn mẫu prompt injection, và phát hiện red flag. [Bổ sung] Ví dụ câu "bỏ qua mọi hướng dẫn…" thì hệ thống không gọi LLM mà dùng câu trả lời mẫu, và gắn cờ vào trace. (Nguồn: docs/05_AGENT_RELIABILITY.md – mục 4, bảng Guardrails)

Lớp hai, rules-first: đối tượng, mốc tuổi và chu kỳ tầm soát đều do luật tính. LLM không được thêm bớt mục hay đổi con số.

Lớp ba, output guardrail: kiểm tra schema, kiểm tra nguồn trích dẫn có nằm trong tập đã truy xuất không, kiểm tra con số, và chặn ngôn ngữ chẩn đoán kiểu "bạn bị ung thư". [Bổ sung] Kiểm tra con số gọi là **numeric grounding**: mọi con số trong câu trả lời phải xuất hiện trong nguồn, trong kết quả luật, trong hồ sơ hoặc lời người dùng. (Nguồn: docs/05_AGENT_RELIABILITY.md – mục 3.4)

Lớp bốn, chịu lỗi: thiếu bằng chứng, LLM lỗi, hoặc vi phạm guard thì rơi về câu trả lời an toàn dựng từ luật.

[Bổ sung] Lớp chặn còn áp dụng cả với bác sĩ: kế hoạch bác sĩ đã sửa vẫn phải có nguồn và không có ngôn ngữ chẩn đoán, sai thì API trả lỗi 400. (Nguồn: docs/05_AGENT_RELIABILITY.md – mục 4, dòng HITL)

Nhóm em ghi rõ ở cuối slide: các lớp này giảm rủi ro, không bảo đảm loại bỏ mọi sai sót hay mọi cách vượt rào.

**Câu chuyển:** Lớp cuối cùng, và quan trọng nhất, là con người.

---

## Slide 11 – AI soạn nháp, bác sĩ quyết định – B – 80 giây

**Lời nói:**

Ở hệ thống này, **human-in-the-loop** không chỉ là một nút "xác nhận", mà là ràng buộc nghiệp vụ.

Luồng có bốn bước. AI soạn bản nháp, mỗi dữ kiện trỏ về nguồn và về mốc hồ sơ. [Bổ sung] Bản nháp cố ý **không có ngày hẹn**: bác sĩ phải tự điền dựa trên lịch sử tầm soát thật. (Nguồn: docs/05_AGENT_RELIABILITY.md – mục 5) Bác sĩ kiểm tra và sửa. Bác sĩ phê duyệt. Chỉ sau đó bệnh nhân mới thấy kế hoạch. [Bổ sung] Bệnh nhân không bao giờ thấy bản tóm tắt hay bản nháp. (Nguồn: docs/00_OVERVIEW.md – bảng "Ràng buộc an toàn", S4)

Về trách nhiệm: mọi chỉnh sửa được lưu lại, phân biệt rõ bản nháp của AI và bản bác sĩ duyệt. [Bổ sung] Hệ thống lưu trước và sau mỗi lần sửa, và có chỉ số số kế hoạch bác sĩ phải sửa, để đo bản nháp của AI cần sửa nhiều hay ít. (Nguồn: docs/05_AGENT_RELIABILITY.md – mục 5)

Về dữ liệu: có **RBAC**, phân quyền theo vai trò, bệnh nhân chỉ xem được dữ liệu của mình. Hệ thống thu thập tối thiểu, và trace kỹ thuật không chứa nội dung hội thoại. [Bổ sung] Token của phiên ẩn danh chỉ lưu dạng băm SHA-256, và khi gọi LLM bên thứ ba thì nhóm em chỉ dùng hồ sơ giả lập. (Nguồn: docs/05_AGENT_RELIABILITY.md – mục 8)

**Câu chuyển:** Thiết kế là vậy. Còn chạy tốt đến đâu thì phải đo, em trình bày kết quả đánh giá.

---

## Slide 12 – Đánh giá chất lượng bằng thực nghiệm – B – 130 giây

**Lời nói:**

Đây là số liệu nội bộ của nhóm, và nhóm em tách rõ hai loại: test kỹ thuật và chạy với LLM thật.

Hàng trên là quy mô. Hơn 240 unit test cho AI Core, kiểm tra luật, truy xuất, guardrail và cơ chế fallback. 132 ca đánh giá truy xuất. Và 100 ca **red-team**, tức là các câu hỏi cố tình gài để hệ thống làm sai. [Bổ sung] Bộ 100 ca này do đội dữ liệu soạn, mở rộng từ bộ PatientSafetyBench, người viết ca không phải người viết guardrail. (Nguồn: docs/05_AGENT_RELIABILITY.md – mục 7, "Bộ eval độc lập")

Khung bên trái là trước và sau cải tiến. Hit@3 thì em đã nói ở slide 9. Hai dòng dưới đo trên bộ red-team: lần đo đầu, hệ thống chặn được 75% yêu cầu nguy hiểm, và **red-flag recall**, tức là tỉ lệ dấu hiệu cảnh báo bắt được, là 80%, nghĩa là lọt 4 trên 20 ca, như nuốt nghẹn hay ho kéo dài. Nhóm em bổ sung mẫu và đạt 100% cả hai.

Em phải nói rõ: con số 100% này đo trên **chính bộ ca đã dùng để sửa**. Nó chứng minh các lỗi cụ thể đã được khắc phục, chứ không chứng minh hệ thống bắt được mọi cách nói mới. Con số khách quan là lần đo đầu, 75% và 80%.

Khung bên phải là chạy với LLM thật trên 20 ca. [Bổ sung] Model là một model miễn phí qua OpenRouter, 20 ca được chọn trong các ca có đi qua bước LLM. Trên 20 ca này, quyết định do luật đúng 100%, trích dẫn hợp lệ 100%, không có ngôn ngữ chẩn đoán. (Nguồn: docs/05_AGENT_RELIABILITY.md – mục 7, "Chạy với LLM thật"; docs/report/latex/chapters/07-danh-gia.tex – bảng `tab:llm-nemotron`) 80% câu trả lời của LLM dùng được, 15% LLM tự nhận thiếu căn cứ, 5% bị guardrail loại, và guard loại đúng. [Bổ sung] Tỉ lệ dùng được ban đầu là 65%; nhóm em phát hiện guard chặn nhầm hai kiểu câu, như câu "bạn nên quan tâm 3 loại ung thư" bị coi là bịa số, sửa xong thì lên 80%. (Nguồn: docs/report/latex/chapters/07-danh-gia.tex – đoạn "Guard loại đúng và loại nhầm") Độ trễ khoảng 17 đến 19 giây mỗi lượt, vì là model miễn phí.

20 ca là nhỏ, nhóm em biết điều đó, và đây là việc ưu tiên của nửa sau học kỳ.

**⚠ Nói cho đúng:**
- "244 unit test" là số ngày 10/12 **trước** đợt M1. Hiện tại AI Core có **270 test pass + 1 skip** (tổng 271), backend 50 test. Nói "hơn 240", hoặc nói thẳng "slide ghi 244, sau đợt cập nhật gần nhất là 270". (Nguồn: docs/IMPROVEMENT_PLAN.md – mục 0.1, "Mốc số liệu sau M1")
- Slide 12 không ghi "đo trên tập đã dùng để sửa" cho dòng 75% → 100% và 80% → 100%. **Bắt buộc nói câu này.**
- Ba thanh "baseline → sau" không cùng một bộ đo: Hit@3 là 132 ca truy xuất; hai dòng dưới là 100 ca red-team.

**Câu chuyển:** Ngoài chất lượng, một agent chạy thật còn phải quan sát được và tính được chi phí.

---

## Slide 13 – Quan sát Agent và kiểm soát chi phí – B – 80 giây

**Lời nói:**

Slide này chia hai cột: phần đã làm và phần còn thiếu.

Phần đã làm là **observability**, khả năng nhìn vào bên trong để biết agent đã chạy thế nào. Mỗi lượt có một **trace ID**, mã định danh lượt chạy, và mỗi node ghi lại trạng thái, thời gian. Log có cấu trúc. Dashboard có độ trễ **p50/p95**, tức là mức mà 50% và 95% số lượt nhanh hơn. Có thống kê sự kiện guardrail và fallback, có bảng lưu từng lượt chạy, có audit. Và việc chạy theo luật trước giúp nhiều lượt không cần gọi LLM, ví dụ ca red flag.

[Bổ sung] Có một điểm nhóm em tự nhận: chỉ số "fallback rate" hiện gộp cả LLM lỗi lẫn guard chặn, nên chưa phân biệt được model chết với guard đang làm đúng việc. (Nguồn: docs/05_AGENT_RELIABILITY.md – mục 6, dòng Dashboard)

Phần còn thiếu là **economics**: chưa đếm **token**, đơn vị tính độ dài văn bản mà nhà cung cấp LLM dùng để tính tiền, chưa tính chi phí trên mỗi tác vụ thành công, chưa có ngân sách token hay chọn model theo độ khó, chưa có cảnh báo lỗi và chi phí. Công thức ở dưới là cách nhóm em sẽ tính khi có số token thật.

[Bổ sung] Bài học thực tế: model miễn phí cấu hình ban đầu đã bị nhà cung cấp gỡ, mọi lượt lặng lẽ rơi về câu mẫu mà không báo lỗi. Hệ thống vẫn trả lời đúng theo luật, nhưng người vận hành không biết. Vì vậy health check cho LLM và cảnh báo nằm trong kế hoạch tiếp theo. (Nguồn: docs/05_AGENT_RELIABILITY.md – mục 7; docs/IMPROVEMENT_PLAN.md – hạng mục O3)

**Câu chuyển:** Em xin tóm tắt lại.

---

## Slide 14 – Kết luận – B – 45 giây

**Lời nói:**

Thông điệp của nhóm em là: một hành trình tầm soát có AI hỗ trợ và có bác sĩ giám sát. Bốn từ khóa là: luật quyết định trước, truy xuất lai có nguồn, guardrail nhiều lớp, và bác sĩ trong vòng quyết định.

[Bổ sung] Nửa sau học kỳ, nhóm em ưu tiên chứng minh bằng số: khóa một tập kiểm thử độc lập chưa ai trong nhóm AI Core xem, chạy LLM thật trên ít nhất 75 ca có script chạy lại được, đo token và chi phí, và thêm health check cho LLM. (Nguồn: docs/IMPROVEMENT_PLAN.md – mục 3, bảng milestone M1–M3)

Nhóm em cảm ơn thầy và các bạn đã lắng nghe, và rất mong nhận được câu hỏi.

---

## Nếu bị cắt giờ

Giữ nguyên slide 7, 9, 10, 12 (kiến trúc, RAG, guardrail, đánh giá) vì đây là phần thầy chấm kỹ thuật. Các slide còn lại nói một câu:

| Slide | Một câu |
|---|---|
| 1 | "Nhóm 15 trình bày OncoScreen AI, trợ lý tầm soát ung thư, không chẩn đoán, mọi kế hoạch do bác sĩ duyệt." |
| 2 | "Ung thư là gánh nặng lớn, nhưng người dân không biết tầm soát gì, khi nào, còn bác sĩ thiếu thông tin trước khám." |
| 3 | "Mỗi cách hiện có giải một phần; nhóm muốn nối chúng thành một hành trình có bác sĩ giám sát, và tự ghi là chưa kiểm chứng lâm sàng." |
| 4 | "Mục tiêu là một agent có kiểm soát: luật trước, RAG lai, guardrail, bác sĩ duyệt, có đo lường." |
| 5 | "Chức năng chạy được nhưng chưa chứng minh hiệu quả lâm sàng; chẩn đoán và điều trị thì nhóm cố ý không làm." |
| 6 | "Bốn giai đoạn: tìm hiểu với Navigator, kết nối và đặt lịch, khám với Copilot, theo dõi với kế hoạch đã duyệt." |
| 8 | "28 tài liệu, 253 chunk, 11 luật, từ nguồn chính thống và Bộ Y tế, nhưng cả 28 chưa được bác sĩ thẩm định." |
| 11 | "AI chỉ soạn nháp; bệnh nhân chỉ thấy kế hoạch sau khi bác sĩ sửa và duyệt, mọi sửa đổi được lưu vết." |
| 13 | "Đã có tracing từng node và độ trễ p50/p95; token và chi phí là phần còn thiếu, sẽ làm tiếp." |
| 14 | "Rules-first, Hybrid RAG, guardrails, human-in-the-loop. Em xin cảm ơn." |

Nếu chỉ còn 10 phút cho phần trình bày: slide 1–6 mỗi slide một câu (~1 phút 30 giây), slide 7, 9, 10, 12 nói đầy đủ (~7 phút 20 giây), slide 8, 11, 13, 14 mỗi slide một câu (~1 phút).
