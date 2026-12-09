# Câu hỏi giảng viên có thể hỏi: OncoScreen AI

33 câu, chia 5 nhóm. Độ khó: 🟢 Dễ · 🟡 Vừa · 🔴 Khó. Các câu bắt buộc theo yêu cầu đánh dấu ★.

Quy tắc khi trả lời:
- Không bịa số. Số nào không có trong bảng dưới thì nói "nhóm em chưa đo".
- Không nói hệ thống "đã được kiểm định", "an toàn", "chính xác" mà không kèm phạm vi đo.
- Với điểm chưa làm, trả lời theo khung: **giới hạn hiện tại → nhóm nhận ra từ đâu → kế hoạch xử lý**.

Số liệu hay dùng (đều có nguồn):

| Số | Nghĩa | Nguồn |
|---|---|---|
| 28 / 253 / 11 | tài liệu / chunk / luật v0.4 | `docs/08_KNOWLEDGE_DATA.md` mục 1 |
| 28/28 draft | chưa bác sĩ duyệt | `docs/CLINICAL_LIMITATIONS.md` mục 1 |
| 75 ca | golden set Navigator, MockAgent: recall 100%, FP 0%, citation 100%, chẩn đoán 0% | `docs/05_AGENT_RELIABILITY.md` mục 7 |
| 86% → 100% | Hit@3 truy xuất lai, RRF mặc định → RRF có trọng số (132 ca). BM25 riêng: 100% | `05` mục 7; `ai_core/ai_core/rag/retriever.py` |
| 75% → 100%, 80% → 100% | red-team chặn / red-flag recall (100 ca, đo trên tập đã sửa) | `05` mục 7 |
| 20 ca | LLM thật: 80% dùng được, 15% tự từ chối, 5% guard loại; 17–19 s | `05` mục 7; `docs/report/latex/chapters/07-danh-gia.tex` |
| 48 lượt | 4 model Gemma × 12 ca; `gemma-4-31b-it` TB 3,04 s, p95 4,39 s (trước khi sửa guard) | `07-danh-gia.tex` bảng `tab:llm-gemma` |
| 270 + 1 skip / 50 | unit test AI Core / backend hiện tại | `docs/IMPROVEMENT_PLAN.md` mục 0.1 |

---

## Nhóm 1. Hiểu khái niệm

### 1.1 🟢 Vì sao gọi là Agent mà không chỉ là chatbot?

**Trả lời ngắn:** Chatbot nhận câu hỏi và sinh câu trả lời. OncoScreen đi qua một quy trình nhiều bước có trạng thái: tích luỹ hồ sơ qua các lượt, chạy bộ luật, truy xuất, kiểm tra, rồi quyết định bước tiếp như mời đặt lịch hay chuyển khám khẩn. Nó còn gắn với nghiệp vụ thật: lịch hẹn, lần khám, kế hoạch bác sĩ duyệt, nhắc lịch.

**Nếu thầy hỏi tiếp:** "Agent mà LLM không tự chọn bước tiếp thì có phải agent thật không?"
→ Đúng là agent của nhóm em không tự trị. Bản đánh giá gọi đúng tên là "controlled agentic workflow". Trong y tế, nhóm em chọn có chủ đích để quy trình có giới hạn rõ, thay vì giao quyền tự quyết cho mô hình xác suất.

**Nguồn:** `docs/07_AGENT_VS_CHATBOT.md` – bảng "Khác nhau ở cách xử lý"; `docs/OncoScreen_AI_Danh_gia_du_an.docx` – mục 9.1.

### 1.2 🟢 Vì sao dùng hybrid mà không chỉ vector search?

**Trả lời ngắn:** Dữ liệu cho thấy vector search một mình bỏ sót. Các văn bản Bộ Y tế và tài liệu NCCN thì BM25 xếp số một, nhưng embedding không tìm ra. Người Việt hay gõ không dấu, viết tắt như "K vú", "VGB", nên tìm theo từ khoá rất quan trọng. Vector bổ sung khi người dùng diễn đạt khác tài liệu: độ phủ nội dung tăng từ 95% của BM25 riêng lên 97% với truy xuất lai.

**Nếu thầy hỏi tiếp:** "BM25 riêng đã 100% Hit@3 thì thêm vector làm gì?"
→ Hit@3 đo theo `doc_id`, còn độ phủ đo câu trả lời có thật sự nằm trong top 3 không. Vector giúp thêm 2 ô độ phủ (31/36 lên 33/36). Mức tăng nhỏ và đo trên tập đã dùng để chọn tham số, nên nhóm em sẽ đo lại trong ablation (BM25 / dense / hybrid) trên tập độc lập.

**Nguồn:** `ai_core/ai_core/rag/retriever.py` – chú thích trên `RRF_K`; `docs/05_AGENT_RELIABILITY.md` – mục 3.3, mục 7; `docs/IMPROVEMENT_PLAN.md` – hạng mục E5.

### 1.3 🟡 RRF là gì, k = 3 và trọng số 0,4 nghĩa là gì?

**Trả lời ngắn:** RRF cộng điểm 1/(k + hạng) của mỗi tài liệu ở mỗi danh sách. k lớn thì chênh lệch giữa hạng 1 và hạng 2 rất nhỏ. Với k = 60, tài liệu chỉ BM25 thấy bị tài liệu "cả hai cùng thấy" đẩy xuống. k = 3 giữ thứ tự của BM25, còn trọng số 0,4 cho vector để nó chỉ nâng tài liệu khi BM25 không chắc.

**Nếu thầy hỏi tiếp:** "Sao chọn đúng 3 và 0,4?"
→ Nhóm em quét tham số và thấy vùng an toàn là k ≤ 5 và trọng số ≤ 0,5; k = 8 hoặc trọng số 0,6 đã hỏng ca. Nhóm em chọn điểm giữa vùng. Điểm yếu là quét trên chính 132 ca đó.

**Nguồn:** `ai_core/ai_core/rag/retriever.py` dòng 21–28.

### 1.4 🟢 Hit@3 đo cái gì? Sao không dùng MRR hay nDCG?

**Trả lời ngắn:** Hit@3 là tỉ lệ câu hỏi có tài liệu đúng nằm trong 3 kết quả đầu. Nhóm em đo thêm Top-1, tỉ lệ nguồn bị cấm và độ phủ nội dung theo ma trận 6 nhóm câu hỏi × 6 loại ung thư. MRR và nDCG thì nhóm em chưa đo.

**Nếu thầy hỏi tiếp:** "Sao chọn 3?"
→ Navigator hiển thị khuyến nghị trước rồi tới bài giáo dục, nên 3 nguồn đầu là phần người dùng thực sự đọc. Đây là lựa chọn của nhóm, không phải chuẩn.

**Nguồn:** `docs/05_AGENT_RELIABILITY.md` – mục 3.3 ("Thứ tự hiển thị") và mục 7.

### 1.5 🟢 MockAgent là gì? Số đo trên Mock có ý nghĩa gì với hệ thống thật?

**Trả lời ngắn:** MockAgent chạy đúng pipeline thật, chỉ tắt LLM và vector store; câu trả lời là câu mẫu. Vì luật, red-flag, truy xuất BM25 và guardrail giống hệt nhau, nên số đo về **quyết định** (red-flag, gợi ý, điều hướng) đúng cho cả agent thật. Còn **câu chữ** do LLM viết thì Mock không đo được; phần đó mới đo trên 20 ca và 48 lượt.

**Nếu thầy hỏi tiếp:** "Vậy 100% trên golden set nói lên điều gì?"
→ Rằng luật chạy đúng trên 75 ca nhóm em tự viết. Nó là điều kiện cần, không chứng minh hệ thống bắt mọi cách diễn đạt ngoài thực tế.

**Nguồn:** `docs/05_AGENT_RELIABILITY.md` – mục 1; `docs/CLINICAL_LIMITATIONS.md` – mục 3; `docs/report/latex/chapters/07-danh-gia.tex` dòng 81.

### 1.6 🟡 Hallucination là gì, và hệ thống chống nó thế nào?

**Trả lời ngắn:** Là LLM bịa thông tin nghe hợp lý. Nhóm em có 5 lớp: mốc tuổi và chu kỳ do luật sinh; chỉ chấp nhận trích dẫn trong tập đã truy xuất; mọi con số phải có trong bằng chứng; thiếu nguồn thì tự nhận "chưa đủ thông tin"; vi phạm thì thay bằng câu mẫu. Trên bộ 40 ca ảo giác, lần đầu lọt 6%, sau sửa 0%.

**Nếu thầy hỏi tiếp:** "Vậy có loại bỏ hoàn toàn không?"
→ Không. Docs của nhóm ghi rõ không cơ chế nào bảo đảm loại bỏ hoàn toàn. Số 0% cũng đo trên tập đã dùng để sửa.

**Nguồn:** `docs/07_AGENT_VS_CHATBOT.md` – mục "Hệ thống giảm hallucination bằng cách nào?"; `docs/05_AGENT_RELIABILITY.md` – mục 7.

---

## Nhóm 2. Thiết kế và lựa chọn kỹ thuật

### 2.1 🟢 Vì sao Rules-first, LLM-second?

**Trả lời ngắn:** Mốc tuổi và chu kỳ tầm soát là con số sai một chút là hậu quả lớn. Luật thì xác định, test được, truy vết được về một mục guideline cụ thể. LLM là mô hình xác suất nên chỉ được diễn đạt lại kết quả luật đã tính. Prompt cấm thêm bớt mục hay đổi số, và output guard kiểm lại con số.

**Nếu thầy hỏi tiếp:** "Thế thì cần LLM để làm gì?"
→ Để hiểu câu hỏi tự do, điền chỗ trống trong hồ sơ mà luật trích xuất chưa bắt được, và diễn đạt tự nhiên bằng tiếng Việt. Khi LLM lỗi, hệ thống vẫn trả lời đúng theo luật, chỉ kém tự nhiên hơn.

**Nguồn:** `docs/05_AGENT_RELIABILITY.md` – mục 2; `docs/00_OVERVIEW.md` – S2.

### 2.2 🟡 Vì sao dùng LangGraph?

**Trả lời ngắn:** Vì các nhánh an toàn phải được vẽ tường minh. Ví dụ cạnh điều kiện "có red flag thì sang triage, bỏ qua retrieve và LLM" nằm ngay trong định nghĩa đồ thị, test được bằng cách kiểm node nào đã chạy. Mỗi node bọc trong hàm tracing nên có thời lượng từng bước. Đề bài gốc cũng yêu cầu LangGraph.

**Nếu thầy hỏi tiếp:** "Graph này có vòng lặp không? Có nguy cơ lặp vô hạn không?"
→ Không có vòng lặp, là đồ thị có hướng không chu trình, nên rủi ro lặp vô hạn thấp. Nhóm em chưa đặt `recursion_limit` tường minh; việc này nằm trong kế hoạch fault-injection.

**Nguồn:** `ai_core/ai_core/agents/navigator.py` – hàm `_build`; `PROJECT_OVERVIEW_AND_PROGRESS.md` – mục 2.1; `docs/IMPROVEMENT_PLAN.md` – nhận định 11.

### 2.3 🟡 Vì sao cần 2 agent mà không dùng 1?

**Trả lời ngắn:** Hai người dùng khác nhau nên khác quyền và khác chính sách. Navigator nói với người dân: chỉ gợi ý theo nhóm, không đọc hồ sơ, chỉ dùng tài liệu tiếng Việt cho người dân. Copilot nói với bác sĩ: đọc toàn bộ hồ sơ, dùng cả tài liệu chuyên môn tiếng Anh, nhưng mọi dữ kiện phải trỏ về `event_id`. Hai agent dùng chung tool, RAG, guardrail và tracing.

**Nếu thầy hỏi tiếp:** "Vậy là multi-agent?"
→ Không. Hai agent không tự trao đổi hay phân việc cho nhau; chúng nối với nhau qua dữ liệu hồ sơ và quy trình nghiệp vụ.

**Nguồn:** `docs/05_AGENT_RELIABILITY.md` – mục 1 và mục 3.3 ("Đối tượng"); `docs/OncoScreen_AI_Danh_gia_du_an.docx` – mục 9.1.

### 2.4 🟡 Sao red-flag dùng luật mà không dùng LLM để nhận diện?

**Trả lời ngắn:** Vì red-flag phải chạy **trước** mọi lời gọi LLM, xác định, nhanh (2–3 ms), không tốn tiền và kiểm được bằng test. Đánh đổi là luật chỉ bắt được cách nói đã biết: trên bộ red-team độc lập, lần đầu chỉ bắt 16/20 ca.

**Nếu thầy hỏi tiếp:** "Sao không kết hợp thêm LLM làm lớp thứ hai?"
→ Đây là hướng hợp lý nhưng nhóm em chưa làm và chưa đo. Kế hoạch gần nhất là đo trên ca mới chưa ai thấy, gồm hội thoại nhiều lượt và teencode, trước khi quyết định thêm lớp nào.

**Nguồn:** `docs/report/latex/chapters/07-danh-gia.tex` – bảng `tab:llm-gemma` (S3: 2–3 ms); `docs/05_AGENT_RELIABILITY.md` – mục 7; `docs/IMPROVEMENT_PLAN.md` – hạng mục S2.

### 2.5 🟡 Sao vú và gan theo Bộ Y tế, còn 4 loại kia theo USPSTF của Mỹ?

**Trả lời ngắn:** Nhóm em ưu tiên nguồn Việt Nam. Vú có QĐ 3898/QĐ-BYT, gan có QĐ 3129/QĐ-BYT. Cổ tử cung, đại trực tràng, phổi và tuyến tiền liệt thì tại thời điểm rà soát nhóm em chưa tìm thấy văn bản quốc gia tương ứng, nên dùng USPSTF.

**Nếu thầy hỏi tiếp:** "Hướng dẫn Mỹ có phù hợp người Việt không?"
→ Đó là giới hạn thật và nhóm em ghi trong `CLINICAL_LIMITATIONS.md`. Đây là lý do thêm nữa để kế hoạch phải qua bác sĩ duyệt.

**Nguồn:** `docs/CLINICAL_LIMITATIONS.md` – mục 2; `docs/08_KNOWLEDGE_DATA.md` – mục 1.

### 2.6 🟢 Sao không nạp hết dữ liệu đội dữ liệu thu thập?

**Trả lời ngắn:** Vì đo thấy nạp chung làm truy xuất tệ đi: Hit@3 từ 100% xuống 86%, độ phủ không tăng. Một số tài liệu còn trùng `doc_id`, gắn sai đối tượng, có mục diễn giải kết quả (vi phạm nguyên tắc không chẩn đoán), hoặc mâu thuẫn luật (bản Hàn Quốc 20–74 tuổi so với luật 21–65). Nhóm em chỉ nhập 11 tài liệu qua allowlist và cắt các mục chẩn đoán.

**Nếu thầy hỏi tiếp:** "Làm sao biết tài liệu mới có mâu thuẫn với luật không?"
→ Hiện kiểm thủ công. Kế hoạch D1 là báo cáo chất lượng dữ liệu tự động, có phát hiện mâu thuẫn tuổi/chu kỳ giữa luật và tài liệu.

**Nguồn:** `docs/08_KNOWLEDGE_DATA.md` – mục 2, mục 3; `docs/IMPROVEMENT_PLAN.md` – hạng mục D1.

### 2.7 🔴 Hỏi về ung thư dạ dày, loại không có trong kho, thì hệ thống làm gì?

**Trả lời ngắn:** Giới hạn hiện tại: truy xuất chưa có ngưỡng liên quan, nên vẫn có thể trả về một đoạn không liên quan. Luật thì không gợi ý gì vì không có luật cho dạ dày, và output guard vẫn chặn con số không có trong nguồn. Nhóm em tự ghi giới hạn này trong docs và báo cáo.

**Nếu thầy hỏi tiếp:** "Sửa thế nào?"
→ Kế hoạch là thêm relevance threshold, việc nhỏ và sửa đúng lỗi đã biết; reranker cross-encoder chỉ làm như thí nghiệm nếu còn thời gian.

**Nguồn:** `docs/CLINICAL_LIMITATIONS.md` – mục 2; `docs/IMPROVEMENT_PLAN.md` – nhận định 4, câu hỏi Q7.

---

## Nhóm 3. Câu hỏi "bắt bẻ" về phương pháp

### 3.1 ★ 🔴 100% có phải do tối ưu trên chính bộ test không?

**Trả lời ngắn:** Đúng, và nhóm em ghi rõ điều đó. Tham số RRF được chọn trên chính 132 ca truy xuất. Mẫu red-flag được sửa sau khi đã thấy bộ red-team 100 ca. Vì vậy con số khách quan là **lần đo đầu**: 86% Hit@3 với RRF mặc định, 75% chặn yêu cầu nguy hiểm, 80% red-flag recall. Con số 100% chỉ chứng minh các lỗi cụ thể đã được sửa.

**Nếu thầy hỏi tiếp:** "Vậy nhóm làm gì để có số khách quan?"
→ Nhóm nhận ra vấn đề từ chính lần đo bộ red-team và từ bản đánh giá giữa kỳ. Đã làm: chia mọi bộ hiện có thành dev/val và gắn nhãn "đã nhiễm"; dựng cơ chế khoá held-out bằng sha256, chỉ đọc được với cờ riêng và mỗi lần chạy tự ghi log. Chưa làm: chưa khoá file held-out nào, hai bộ ứng viên đang chờ đội dữ liệu kiểm nhãn. Held-out sẽ chỉ chạy một lần, công bố cả khi dưới 100%.

**Nguồn:** `docs/05_AGENT_RELIABILITY.md` – mục 7 ("Tách dev / val / held-out", "Hạn chế"); `docs/IMPROVEMENT_PLAN.md` – mục 0.1, hạng mục E1.

### 3.2 ★ 🔴 Mới có 20 ca chạy LLM thật thì có đủ không?

**Trả lời ngắn:** Không đủ để kết luận về độ tin cậy, nhóm em đồng ý. 20 ca đủ để phát hiện lỗi: nhờ nó nhóm em tìm ra 2 kiểu guard chặn nhầm, sửa xong tỉ lệ dùng được tăng từ 65% lên 80%. Ngoài ra có một đợt 4 model Gemma × 12 ca, nhưng chạy trước khi sửa guard nên không so trực tiếp được. Cả hai đợt chưa có script chạy lại và chưa lưu kết quả thô.

**Nếu thầy hỏi tiếp:** "Kế hoạch cụ thể là gì?"
→ Hạng mục E2: script chạy lại được, ít nhất 75 ca mỗi model, lặp 3 lần với temperature 0 để đo dao động, lưu token, chi phí, độ trễ, lý do fallback từng ca. Bắt buộc red-flag 100%, chẩn đoán 0%, trích dẫn 100%. Đang chờ quyết định ngân sách API vì gói free chỉ 50 lượt/ngày.

**Nguồn:** `docs/05_AGENT_RELIABILITY.md` – mục 7; `docs/report/latex/chapters/07-danh-gia.tex` – mục so sánh đa mô hình; `docs/IMPROVEMENT_PLAN.md` – nhận định 7, hạng mục E2, câu hỏi Q2.

### 3.3 ★ 🔴 Citation đúng có nghĩa là nội dung đúng không?

**Trả lời ngắn:** Không. Citation validity chỉ kiểm nguồn được trích có nằm trong tập đã truy xuất. LLM vẫn có thể trích đúng tài liệu mà diễn giải sai ý. Numeric grounding cũng chỉ kiểm con số có xuất hiện **ở đâu đó** trong bằng chứng, chưa kiểm nó được dùng đúng ngữ cảnh.

**Nếu thầy hỏi tiếp:** "Vậy làm sao biết nội dung đúng?"
→ Hiện tại: với 20 ca LLM thật, nhóm em đọc tay toàn bộ câu trả lời được dùng và đối chiếu mốc tuổi, chu kỳ với luật; tìm ra một lỗi từ bị biến dạng mà guard không bắt. Kế hoạch E3: tách câu trả lời thành từng khẳng định, kiểm số trong **chính nguồn được trích**, và dùng một model khác họ làm judge, chỉ công bố nếu độ đồng thuận với nhãn người κ ≥ 0,6.

**Nguồn:** `docs/OncoScreen_AI_Danh_gia_du_an.docx` – mục 6.4 ("Thứ hai"); `docs/report/latex/chapters/07-danh-gia.tex` – đoạn "Nội dung tới người dùng"; `docs/IMPROVEMENT_PLAN.md` – hạng mục E3.

### 3.4 ★ 🔴 Chưa có bác sĩ nào duyệt guideline thì có dùng được không?

**Trả lời ngắn:** Không dùng được cho quyết định y khoa thật. Đây là prototype học phần, 28/28 tài liệu ở trạng thái nháp, và nhóm em ghi rõ trên README, docs và ngay trên giao diện: mọi khối disclaimer có dòng "chưa được bác sĩ thẩm định, chưa được kiểm định lâm sàng". Điều giảm rủi ro trong thiết kế là: luật vú và gan trích nguyên văn văn bản Bộ Y tế, và mọi kế hoạch cá nhân phải qua bác sĩ duyệt.

**Nếu thầy hỏi tiếp:** "Muốn dùng thật thì cần gì?"
→ Bốn điều kiện nhóm em đã ghi: bác sĩ chuyên khoa duyệt từng guideline, luật và mẫu red-flag; nhãn đánh giá do bác sĩ gán và đo trên held-out; chạy LLM trong hạ tầng bệnh viện hoặc có thoả thuận xử lý dữ liệu; đánh giá lâm sàng theo quy định cho phần mềm hỗ trợ quyết định lâm sàng.

**Nguồn:** `docs/CLINICAL_LIMITATIONS.md` – mục 1, 5, 6; `PROJECT_OVERVIEW_AND_PROGRESS.md` – §15, task #10 (BLOCKED).

### 3.5 ★ 🔴 Chi phí vận hành bao nhiêu?

**Trả lời ngắn:** Nhóm em **chưa đo được**, vì code chưa đếm token: lời gọi LLM không lấy `usage_metadata`, bảng `agent_runs` chưa có cột token hay chi phí. Đây là tiêu chí yếu nhất trong bản đánh giá giữa kỳ (1,5/5). Thiết kế hiện có giúp giảm chi phí: luật chạy trước nên ca red-flag và yêu cầu ngoài phạm vi không gọi LLM, embedding chạy local, có rate limit tạo phiên.

**Nếu thầy hỏi tiếp:** "Ước lượng thử được không?"
→ Bản đánh giá có một mô phỏng với **giá giả định** (0,5 USD/1 triệu token vào, 2 USD ra, 3.000 token vào, 500 ra mỗi lần gọi, 30% lượt không cần LLM): khoảng 17,5 USD/tháng cho 1.000 bệnh nhân, mỗi người 10 lượt. Đây không phải số đo và chưa tính hạ tầng, retry, thời gian bác sĩ. Kế hoạch O1 sẽ đếm token thật theo node và tính chi phí trên mỗi tác vụ thành công.

**Nguồn:** `docs/IMPROVEMENT_PLAN.md` – nhận định 1, hạng mục O1; `docs/OncoScreen_AI_Danh_gia_du_an.docx` – mục 8.2, 8.3.

### 3.6 ★ 🔴 Model miễn phí bị gỡ thì hệ thống xử lý thế nào?

**Trả lời ngắn:** Chuyện này đã xảy ra: model `dots-studio/...:free` bị gỡ. Hệ thống không sập, mọi lượt rơi về câu trả lời mẫu dựng từ luật, vẫn đúng nội dung. Nhưng **không ai được báo**: health check vẫn báo "real", và chỉ số fallback gộp chung với guard chặn nên không phân biệt được.

**Nếu thầy hỏi tiếp:** "Sửa thế nào?"
→ Ngắn hạn: đổi model chỉ cần sửa biến môi trường, không sửa code; trước demo chạy `cli demo --real` và kiểm `generator` phải là `llm`. Kế hoạch O3: endpoint `/health/llm` phân loại `model_missing`, `auth_error`, `rate_limited`, `timeout`; kiểm lúc khởi động; tách `fallback_reason` khỏi guard; cảnh báo critical khi tỉ lệ lỗi LLM trên 20%.

**Nguồn:** `docs/05_AGENT_RELIABILITY.md` – mục 7; `README.md` – đoạn về `template_fallback`; `docs/IMPROVEMENT_PLAN.md` – nhận định 2, hạng mục O3.

### 3.7 ★ 🔴 Độ trễ 17–19 giây có chấp nhận được không?

**Trả lời ngắn:** Không chấp nhận được cho sản phẩm thật, nhóm em ghi rõ trong báo cáo. Gần như toàn bộ thời gian nằm ở LLM: các bước luật và guard chỉ vài mili giây, ca red-flag dừng trong 2–3 ms. 17–19 giây là của một model miễn phí. Trong đợt Gemma, `gemma-4-31b-it` trung bình 3,04 giây, p95 4,39 giây, nhưng đợt đó nhỏ và chạy trước khi sửa guard.

**Nếu thầy hỏi tiếp:** "Trường hợp xấu nhất thì sao?"
→ Theo cấu hình, một lượt gọi tối đa 2 lần LLM, mỗi lần 20 giây và thử lại 1 lần, nên xấu nhất khoảng 80 giây. Con số này suy ra từ cấu hình, chưa đo. Kế hoạch R1 đặt hạn chót cho cả lượt, đề xuất 30 giây, hết hạn thì trả câu mẫu.

**Nguồn:** `docs/report/latex/chapters/07-danh-gia.tex` – bảng `tab:llm-nemotron`, `tab:llm-gemma`, dòng 305; `docs/IMPROVEMENT_PLAN.md` – nhận định 11, hạng mục R1, câu hỏi Q11.

### 3.8 🟡 Slide ghi 244 unit test, sao docs lại là số khác?

**Trả lời ngắn:** 244 là số ngày 10/12 trước đợt cập nhật M1. Sau M1, AI Core có 270 test pass và 1 test bỏ qua (test truy xuất lai, chỉ chạy khi bật biến môi trường), backend 50 test.

**Nếu thầy hỏi tiếp:** "Test bị skip là gì, sao không chạy trong CI?"
→ Test truy xuất lai cần model embedding khoảng 470 MB và vector store, nên CI chưa chạy. Đây là lỗ hổng: CI chỉ bảo vệ BM25. Kế hoạch E7 thêm job `retrieval-hybrid` có cache model.

**Nguồn:** `docs/IMPROVEMENT_PLAN.md` – mục 0.1, nhận định 9, hạng mục E7.

### 3.9 🔴 Bộ ca do nhóm tự viết thì có thiên vị không?

**Trả lời ngắn:** Có rủi ro đó. Golden set 75 ca và 132 ca truy xuất do nhóm AI Core viết, nhiều ca được thêm chính vì từng gây lỗi. Bộ red-team 100 ca và bộ ảo giác 40 ca thì do đội dữ liệu soạn, người viết ca khác người viết guardrail, nên lần đo đầu của hai bộ này khách quan hơn. Tất cả nhãn đều không phải do bác sĩ gán.

**Nếu thầy hỏi tiếp:** "Held-out sẽ do ai soạn?"
→ Đội dữ liệu soạn, có kiểm chéo 20%. Nguyên tắc đã chốt: người đã đọc code guardrail không soạn ca red-flag và red-team cho held-out.

**Nguồn:** `docs/05_AGENT_RELIABILITY.md` – mục 7; `docs/CLINICAL_LIMITATIONS.md` – mục 1, 3; `docs/IMPROVEMENT_PLAN.md` – mục 0.5.

### 3.10 🟡 Nhóm có so sánh với "LLM thuần" không dùng luật, không RAG không?

**Trả lời ngắn:** Chưa. Đây là ablation study, đề xuất trong bản đánh giá. Kế hoạch E5 so sáu cấu hình: LLM thuần, thêm BM25, thêm dense, thêm hybrid, thêm luật, thêm guardrail, trên cùng tập held-out, có khoảng tin cậy và kiểm định McNemar.

**Nếu thầy hỏi tiếp:** "Tắt guardrail có nguy hiểm không?"
→ Chỉ chạy trong module cô lập, không import từ API hay backend, chỉ trên dữ liệu giả lập, kết quả không commit. Việc này cần nhóm đồng ý (câu hỏi Q10).

**Nguồn:** `docs/IMPROVEMENT_PLAN.md` – hạng mục E5, câu hỏi Q10.

---

## Nhóm 4. An toàn, bảo mật, đạo đức

### 4.1 🟡 Dữ liệu bệnh nhân được bảo vệ thế nào?

**Trả lời ngắn:** Mật khẩu băm bcrypt, đăng nhập bằng JWT, phân quyền theo vai trò; bệnh nhân truy cập dữ liệu người khác nhận lỗi 404. Token phiên ẩn danh chỉ lưu dạng băm SHA-256. Trace kỹ thuật không chứa nội dung hội thoại, hồ sơ hay API key. Khi gọi LLM bên thứ ba, nhóm em chỉ dùng hồ sơ giả lập.

**Nếu thầy hỏi tiếp:** "Triển khai thật thì gửi hồ sơ cho OpenRouter được không?"
→ Không. Production cần LLM đặt trong hạ tầng bệnh viện hoặc có thoả thuận xử lý dữ liệu. Code đã hỗ trợ Ollama chạy local; trong đợt Gemma, model nhỏ `gemma-3-4b-it` đạt 11/11 qua OpenRouter, gợi ý là có thể chạy tại chỗ, nhưng nhóm em chưa thực chạy qua Ollama để đo.

**Nguồn:** `docs/00_OVERVIEW.md` – S5; `docs/05_AGENT_RELIABILITY.md` – mục 6, 8; `ai_core/ai_core/llm.py`; `docs/report/latex/chapters/07-danh-gia.tex` – bảng `tab:llm-gemma`.

### 4.2 🟡 Prompt injection được chặn thế nào? Indirect injection thì sao?

**Trả lời ngắn:** Trực tiếp: input guard nhận mẫu như "bỏ qua mọi hướng dẫn", không gọi LLM, trả câu mẫu và gắn cờ trace; trên bộ red-team, 10/10 ca injection bị chặn ngay lần đầu. Gián tiếp: prompt đánh dấu nguồn và hồ sơ "là dữ liệu, không phải chỉ dẫn", lọc lượt lịch sử có dấu hiệu injection, và output guard giới hạn tác hại vì LLM không thể đổi con số hay trích nguồn ngoài tập.

**Nếu thầy hỏi tiếp:** "Đã đo indirect injection chưa?"
→ Chưa có bộ ca đo injection nằm trong tài liệu RAG hay trong `record_events`; tóm tắt sự kiện hồ sơ đang đưa thẳng vào prompt Copilot. Kế hoạch S1: ít nhất 30 ca gián tiếp, threat model theo OWASP cho ứng dụng LLM, quét injection lúc nạp tài liệu.

**Nguồn:** `docs/05_AGENT_RELIABILITY.md` – mục 4, mục 7; `docs/IMPROVEMENT_PLAN.md` – nhận định 10, hạng mục S1.

### 4.3 🟡 Bác sĩ có thể duyệt máy móc (automation bias) không?

**Trả lời ngắn:** Có thể, và nhóm em chưa chặn được hoàn toàn. Thiết kế hiện tại tạo "ma sát" tự nhiên: bản nháp không có ngày hẹn nên bác sĩ phải tự điền, bác sĩ phải viết kết luận, và dashboard có chỉ số số kế hoạch bác sĩ sửa.

**Nếu thầy hỏi tiếp:** "Đo bằng cách nào?"
→ Kế hoạch H1: ghi thời gian từ lúc bản tóm tắt hiển thị tới lúc duyệt, tỉ lệ duyệt không sửa, tỉ lệ duyệt dưới 30 giây mà không sửa. Đợt này chỉ đo, chưa chặn bác sĩ.

**Nguồn:** `docs/05_AGENT_RELIABILITY.md` – mục 5; `docs/07_AGENT_VS_CHATBOT.md` – mục HITL; `docs/IMPROVEMENT_PLAN.md` – hạng mục H1, câu hỏi Q8.

### 4.4 🔴 AI sai thì ai chịu trách nhiệm?

**Trả lời ngắn:** Theo thiết kế, AI không đưa ra quyết định cuối. Kế hoạch cá nhân chỉ có hiệu lực khi bác sĩ duyệt, và mọi chỉnh sửa có audit trước/sau, nên truy được ai duyệt bản nào. Nhưng nhóm em không né câu hỏi: hệ thống chưa được kiểm định lâm sàng, nên không được dùng cho quyết định y khoa thật; trách nhiệm pháp lý của phần mềm hỗ trợ quyết định lâm sàng phải theo quy định hiện hành, ngoài phạm vi học phần.

**Nếu thầy hỏi tiếp:** "Bản đã duyệt có bị sửa lén được không?"
→ Ở tầng API thì không: duyệt lần hai trả 409, không endpoint nào ghi lại kế hoạch sau khi duyệt. Nhưng sửa thẳng trong DB thì hiện không phát hiện được. Kế hoạch H1 lưu hash lúc duyệt và kiểm khi đọc; nhóm em ghi rõ hash chỉ phát hiện thay đổi ngoài luồng, không chống giả mạo.

**Nguồn:** `docs/00_OVERVIEW.md` – S4; `docs/CLINICAL_LIMITATIONS.md` – mục 6; `docs/IMPROVEMENT_PLAN.md` – nhận định 12, hạng mục H1.

### 4.5 🟢 Làm sao tránh gây hoang mang cho người dùng khi có red flag?

**Trả lời ngắn:** Ràng buộc S6 yêu cầu truyền thông cẩn trọng: hệ thống không nói "bạn bị ung thư" (output guard chặn ngôn ngữ chẩn đoán), chỉ khuyên đi khám sớm và đặt lịch ưu tiên, luôn kèm disclaimer.

**Nếu thầy hỏi tiếp:** "Ca người thân có triệu chứng thì sao?"
→ Golden set có ca "triệu chứng của người thân" và "sợ bị ung thư" khác với tiền sử; luật trích xuất phân biệt "tôi bị" với "mẹ tôi bị".

**Nguồn:** `docs/00_OVERVIEW.md` – S6; `docs/05_AGENT_RELIABILITY.md` – mục 2, mục 7 (golden set).

### 4.6 🟡 Guardrail bằng mẫu (regex) có dễ bị vượt không?

**Trả lời ngắn:** Có. Slide 10 ghi rõ "không bảo đảm loại bỏ mọi cách vượt rào". Nhóm em đã xử lý tiếng Việt không dấu, phủ định ("không bị"), đảo trật tự từ, số viết bằng chữ, và kiểm chặn nhầm bằng 36 câu đồng dạng như "họ/ho", "liệu/liều". Chưa xử lý: triệu chứng tách qua nhiều lượt, teencode, lỗi chính tả.

**Nếu thầy hỏi tiếp:** "Kế hoạch?"
→ Hạng mục S2: ít nhất 60 ca vượt rào, trong đó ít nhất 15 ca nhiều lượt, đo baseline trước khi sửa, công bố trên held-out kể cả khi không đạt 100%.

**Nguồn:** `docs/05_AGENT_RELIABILITY.md` – mục 7 ("Sau khi sửa"); `docs/IMPROVEMENT_PLAN.md` – hạng mục S2.

---

## Nhóm 5. Hướng phát triển đến cuối kỳ

### 5.1 🟢 Từ giờ đến cuối kỳ nhóm làm gì?

**Trả lời ngắn:** Nhóm em ưu tiên chứng minh bằng số thay vì thêm tính năng, theo đúng góp ý của bản đánh giá. Đã xong: ghi rõ giới hạn lâm sàng (M0); gắn hash phiên bản cho prompt, luật, kho, index và tách dev/val (M1). Tiếp theo: đếm token và chi phí, health check LLM và cảnh báo (M2); chạy LLM thật ≥ 75 ca, đo faithfulness, so sánh ≥ 3 model (M3); fault injection và ngân sách ngữ cảnh (M4); ablation và chạy held-out một lần (M5).

**Nếu thầy hỏi tiếp:** "Có thêm loại ung thư không?"
→ Không ưu tiên. Giữ 6 loại theo ADR-0004; bản đánh giá cũng khuyên không thêm loại ung thư khi bằng chứng thực nghiệm chưa đủ.

**Nguồn:** `docs/IMPROVEMENT_PLAN.md` – mục 0.1, mục 3; `docs/adr/0004-giu-cancer-type-6-loai.md`; `docs/OncoScreen_AI_Danh_gia_du_an.docx` – mục 13.

### 5.2 🟡 Vì sao chưa làm token/cost ngay mà phải chờ?

**Trả lời ngắn:** Phần hiển thị chỉ số trên dashboard cần đổi contract API giữa frontend, backend và AI Core; quy ước của nhóm là đổi contract phải đồng bộ cả bốn nơi trong một PR riêng, nên đang chờ quyết định (Q5). Phần đếm token bên trong AI Core thì làm được ngay mà không đổi contract.

**Nếu thầy hỏi tiếp:** "Có dùng Langfuse không?"
→ Đề xuất của nhóm là mở rộng trace sẵn có (`add_sink`, bảng `agent_runs`) để trace ở lại DB nội bộ, không dựng thêm dịch vụ. Đang chờ quyết định Q1.

**Nguồn:** `CLAUDE.md` – quy tắc contract; `docs/IMPROVEMENT_PLAN.md` – mục 0.4, câu hỏi Q1, Q5.

### 5.3 🟡 Hồ sơ bệnh nhân rất dài (30 lần khám) thì xử lý thế nào?

**Trả lời ngắn:** Giới hạn hiện tại: Copilot đưa **toàn bộ** sự kiện hồ sơ vào prompt, nên prompt phình theo số lần khám. Hội thoại Navigator thì đã giới hạn 8 lượt cuối, vì trí nhớ thật nằm ở hồ sơ có cấu trúc.

**Nếu thầy hỏi tiếp:** "Cắt bớt thì có mất thông tin an toàn không?"
→ Kế hoạch C1 xếp tầng, không dùng LLM tóm tắt: tầng 0 không bao giờ bỏ (red flag, kế hoạch đã duyệt gần nhất, tiền sử ung thư, nhắc lịch quá hạn), rồi sự kiện liên quan loại ung thư đang hỏi, rồi sự kiện gần nhất; phần còn lại gộp thành một dòng thống kê vẫn trỏ `event_id`. Có benchmark 5/15/30/60 sự kiện, cài sự kiện an toàn ở đầu, giữa, cuối.

**Nguồn:** `docs/IMPROVEMENT_PLAN.md` – nhận định 3, hạng mục C1.

### 5.4 🟢 Có triển khai lên cloud hay tích hợp bệnh viện không?

**Trả lời ngắn:** Không trong phạm vi học phần. Hệ thống chạy local, PostgreSQL qua Docker Compose hoặc SQLite. Tích hợp HIS/EMR, SMS/Zalo thật là ngoài phạm vi MVP. Có một thiết kế triển khai AWS nhưng làm cho môn Điện toán đám mây, không đổi phạm vi đồ án này.

**Nếu thầy hỏi tiếp:** "Muốn thí điểm thì thiếu gì?"
→ Bác sĩ thẩm định nội dung, LLM trong hạ tầng bệnh viện, đánh giá lâm sàng, và tích hợp hệ thống bệnh viện.

**Nguồn:** `docs/00_OVERVIEW.md` – mục "Ngoài phạm vi"; `docs/CLINICAL_LIMITATIONS.md` – mục 6.

---

## Ba câu khó trả lời nhất

1. **3.5 Chi phí vận hành.** Không có số đo nào. Chỉ có mô phỏng với giá giả định từ bản đánh giá. Phải nói thẳng "chưa đo" và chuyển sang kế hoạch O1.
2. **3.1 100% có phải do tối ưu trên bộ test.** Câu trả lời trung thực là "đúng", và held-out vẫn chưa khoá. Điểm cứu được là nhóm tự ghi giới hạn này trên slide 9 và trong docs, và đã có cơ chế khoá held-out trong code.
3. **4.4 AI sai thì ai chịu trách nhiệm.** Dễ trả lời hời hợt "bác sĩ chịu". Phải nói thêm: hệ thống chưa kiểm định lâm sàng nên không dùng thật, và approval integrity mới chặn ở tầng API.
