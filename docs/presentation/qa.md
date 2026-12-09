# Câu hỏi giảng viên có thể hỏi: OncoScreen AI

Chỉ gồm câu hỏi **bám vào nội dung slide**. 26 câu, 5 nhóm. Độ khó: 🟢 Dễ · 🟡 Vừa · 🔴 Khó. ★ = câu bắt buộc. [Sx] = slide liên quan.

**Tra nhanh theo slide:** S3 → 1.1 · S5 → 5.2 · S7 → 2.2, 2.3, 2.4 · S8 → 2.5, 3.4 · S9 → 1.2, 1.3, 1.4, 3.1, 3.3 · S10 → 2.1, 4.2, 4.5 · S11 → 4.1, 4.3, 4.4 · S12 → 1.5, 3.1, 3.2, 3.7, 3.8, 3.9 · S13 → 3.5, 3.6, 5.1

Nguyên tắc: không bịa số; số nào chưa đo thì nói "chưa đo"; điểm chưa làm thì nói **giới hạn → nhận ra từ đâu → kế hoạch**.

---

## Nhóm 1. Hiểu khái niệm

### 1.1 🟢 Vì sao gọi là Agent mà không chỉ là chatbot? [S3, S4]
**Trả lời ngắn:** Chatbot nhận câu hỏi và sinh câu trả lời. OncoScreen đi qua quy trình nhiều bước có trạng thái: tích luỹ hồ sơ, chạy luật, truy xuất, kiểm tra, rồi quyết định bước tiếp (mời đặt lịch hay chuyển khám khẩn). Nó gắn với nghiệp vụ thật: lịch hẹn, lần khám, kế hoạch bác sĩ duyệt.
**Nếu thầy hỏi tiếp:** "LLM không tự chọn bước tiếp thì có phải agent thật?" → Không phải agent tự trị; bản đánh giá gọi đúng là "controlled agentic workflow". Trong y tế, nhóm chọn quy trình có giới hạn rõ một cách có chủ đích.
**Nguồn:** `docs/07_AGENT_VS_CHATBOT.md`; `docs/OncoScreen_AI_Danh_gia_du_an.docx` mục 9.1.

### 1.2 🟢 Vì sao dùng hybrid mà không chỉ vector? [S9]
**Trả lời ngắn:** Embedding không tìm ra các văn bản Bộ Y tế và NCCN mà BM25 xếp số một. Người Việt hay gõ không dấu, viết tắt ("K vú", "VGB"), nên tìm theo từ khoá rất quan trọng. Vector bổ sung khi người dùng diễn đạt khác tài liệu: độ phủ nội dung từ 95% (BM25 riêng) lên 97% (lai).
**Nếu thầy hỏi tiếp:** "BM25 riêng đã 100% Hit@3 thì thêm vector làm gì?" → Vector thêm được 2 ô độ phủ (31/36 → 33/36). Mức tăng nhỏ và đo trên tập dùng để chọn tham số, nên cần đo lại trên tập độc lập.
**Nguồn:** `ai_core/ai_core/rag/retriever.py` (chú thích trên `RRF_K`); `docs/05_AGENT_RELIABILITY.md` mục 7.

### 1.3 🟡 Weighted RRF là gì, sao chọn k = 3 và trọng số 0,4? [S9]
**Trả lời ngắn:** RRF cộng điểm 1/(k + hạng) ở mỗi danh sách. Với k = 60, chênh lệch giữa hạng 1 và hạng 2 rất nhỏ nên tài liệu chỉ BM25 tìm thấy bị đẩy khỏi top 3. k = 3 giữ thứ tự BM25; trọng số 0,4 để vector chỉ nâng tài liệu khi BM25 không chắc.
**Nếu thầy hỏi tiếp:** "Sao đúng 3 và 0,4?" → Quét tham số thấy vùng an toàn là k ≤ 5, trọng số ≤ 0,5; nhóm chọn điểm giữa. Điểm yếu: quét trên chính 132 ca.
**Nguồn:** `ai_core/ai_core/rag/retriever.py` dòng 21–28.

### 1.4 🟢 Hit@3 đo cái gì? Baseline 86% nghĩa là gì? [S9, S12]
**Trả lời ngắn:** Hit@3 là tỉ lệ câu hỏi có tài liệu đúng trong 3 kết quả đầu. 86% là truy xuất lai với RRF mặc định; BM25 riêng vốn đã 100%. Cải tiến là sửa cách gộp, đưa truy xuất lai về 100%.
**Nếu thầy hỏi tiếp:** "Sao không đo MRR, nDCG?" → Nhóm đo Hit@3, Top-1, nguồn bị cấm và độ phủ nội dung; MRR, nDCG chưa đo.
**Nguồn:** `docs/05_AGENT_RELIABILITY.md` mục 7.

### 1.5 🟢 "Test kỹ thuật" và "LLM thật" khác nhau thế nào? [S12]
**Trả lời ngắn:** Test kỹ thuật chạy với MockAgent: cùng pipeline nhưng tắt LLM, câu trả lời là câu mẫu. Vì luật, red flag, truy xuất và guardrail giống hệt, số đo về **quyết định** đúng cho cả agent thật. Còn **câu chữ** LLM viết thì chỉ đo được khi chạy LLM thật, mới có 20 ca.
**Nếu thầy hỏi tiếp:** "Vậy 100% trên golden set nói lên gì?" → Luật chạy đúng trên 75 ca nhóm tự viết. Điều kiện cần, không chứng minh bắt được mọi cách diễn đạt thực tế.
**Nguồn:** `docs/05_AGENT_RELIABILITY.md` mục 1; `docs/CLINICAL_LIMITATIONS.md` mục 3.

---

## Nhóm 2. Thiết kế và lựa chọn kỹ thuật

### 2.1 🟢 Vì sao Rules-first, LLM-second? [S10]
**Trả lời ngắn:** Mốc tuổi và chu kỳ tầm soát sai một chút là hậu quả lớn. Luật thì xác định, test được, truy về một mục guideline cụ thể. LLM chỉ diễn đạt lại; prompt cấm đổi số và output guard kiểm lại con số.
**Nếu thầy hỏi tiếp:** "Vậy cần LLM làm gì?" → Hiểu câu hỏi tự do, điền chỗ trống trong hồ sơ, diễn đạt tự nhiên. LLM lỗi thì vẫn trả lời đúng theo luật, chỉ kém tự nhiên.
**Nguồn:** `docs/05_AGENT_RELIABILITY.md` mục 2.

### 2.2 🟡 Vì sao dùng LangGraph? [S7]
**Trả lời ngắn:** Để nhánh an toàn được vẽ tường minh: cạnh "có red flag thì sang triage, bỏ qua truy xuất và LLM" nằm ngay trong định nghĩa đồ thị và test được. Mỗi node có tracing riêng. Đề bài gốc cũng yêu cầu LangGraph.
**Nếu thầy hỏi tiếp:** "Có nguy cơ lặp vô hạn?" → Đồ thị không có vòng lặp nên rủi ro thấp; chưa đặt `recursion_limit` tường minh, nằm trong kế hoạch R1.
**Nguồn:** `ai_core/ai_core/agents/navigator.py` hàm `_build`; `PROJECT_OVERVIEW_AND_PROGRESS.md` mục 2.1; `docs/IMPROVEMENT_PLAN.md` nhận định 11.

### 2.3 🟡 Vì sao cần 2 agent? [S6, S7]
**Trả lời ngắn:** Hai người dùng khác nhau nên khác quyền và chính sách. Navigator nói với người dân: chỉ gợi ý theo nhóm, chỉ dùng tài liệu tiếng Việt cho người dân. Copilot nói với bác sĩ: đọc toàn bộ hồ sơ, dùng cả tài liệu chuyên môn, mọi dữ kiện phải trỏ về `event_id`. Hai agent dùng chung luật, RAG, guardrail, tracing.
**Nếu thầy hỏi tiếp:** "Vậy là multi-agent?" → Không. Hai agent không tự phân việc cho nhau; nối qua hồ sơ và quy trình nghiệp vụ.
**Nguồn:** `docs/05_AGENT_RELIABILITY.md` mục 1, 3.3.

### 2.4 🟡 Sao red flag dùng luật mà không dùng LLM? [S7, S10]
**Trả lời ngắn:** Red flag phải chạy trước mọi lời gọi LLM, xác định, nhanh (2–3 ms), không tốn tiền, test được. Đánh đổi: luật chỉ bắt cách nói đã biết; trên bộ red-team, lần đầu chỉ bắt 16/20 ca.
**Nếu thầy hỏi tiếp:** "Sao không thêm LLM làm lớp hai?" → Hợp lý nhưng chưa làm, chưa đo. Trước hết đo trên ca mới chưa ai thấy (kế hoạch S2).
**Nguồn:** `docs/report/latex/chapters/07-danh-gia.tex` bảng `tab:llm-gemma`; `docs/05_AGENT_RELIABILITY.md` mục 7.

### 2.5 🟡 Nguồn chủ yếu của Mỹ (USPSTF, AASLD) có phù hợp người Việt? [S8]
**Trả lời ngắn:** Nhóm ưu tiên nguồn Việt Nam: luật vú theo QĐ 3898/QĐ-BYT, gan theo QĐ 3129/QĐ-BYT. Bốn loại còn lại chưa tìm thấy văn bản quốc gia nên dùng USPSTF. Đây là giới hạn đã ghi trong docs.
**Nếu thầy hỏi tiếp:** "Vậy xử lý sao?" → Thêm lý do để mọi kế hoạch phải qua bác sĩ duyệt; bổ sung nguồn Bộ Y tế khi có.
**Nguồn:** `docs/CLINICAL_LIMITATIONS.md` mục 2; `docs/08_KNOWLEDGE_DATA.md` mục 1.

---

## Nhóm 3. Câu hỏi "bắt bẻ" về phương pháp

### 3.1 ★ 🔴 100% có phải do tối ưu trên chính bộ test không? [S9, S12]
**Trả lời ngắn:** Đúng, và nhóm ghi rõ trên slide 9. Tham số RRF chọn trên chính 132 ca; mẫu red flag sửa sau khi đã thấy bộ red-team. Con số khách quan là **lần đo đầu**: Hit@3 86%, chặn 75%, red-flag recall 80%.
**Nếu thầy hỏi tiếp:** "Làm gì để có số khách quan?" → Đã chia các bộ hiện có thành dev/val, gắn nhãn "đã nhiễm", dựng cơ chế khoá held-out bằng sha256 và tự ghi log mỗi lần chạy. Chưa khoá file held-out nào; hai bộ ứng viên đang chờ đội dữ liệu kiểm nhãn. Held-out chỉ chạy một lần, công bố cả khi dưới 100%.
**Nguồn:** `docs/05_AGENT_RELIABILITY.md` mục 7; `docs/IMPROVEMENT_PLAN.md` mục 0.1, hạng mục E1.

### 3.2 ★ 🔴 Mới có 20 ca chạy LLM thật thì có đủ không? [S12]
**Trả lời ngắn:** Không đủ để kết luận về độ tin cậy. 20 ca đủ để phát hiện lỗi: nhờ nó nhóm tìm ra 2 kiểu guard chặn nhầm, sửa xong tỉ lệ dùng được tăng từ 65% lên 80%. Đợt này chưa có script chạy lại và chưa lưu kết quả thô.
**Nếu thầy hỏi tiếp:** "Kế hoạch?" → Hạng mục E2: script chạy lại được, ≥ 75 ca mỗi model, lặp 3 lần, lưu token, chi phí, độ trễ từng ca; bắt buộc red-flag 100%, chẩn đoán 0%, trích dẫn 100%. Chờ ngân sách API vì gói free chỉ 50 lượt/ngày.
**Nguồn:** `docs/05_AGENT_RELIABILITY.md` mục 7; `docs/IMPROVEMENT_PLAN.md` nhận định 7, hạng mục E2.

### 3.3 ★ 🔴 Citation đúng có nghĩa là nội dung đúng không? [S9, S10]
**Trả lời ngắn:** Không. Kiểm trích dẫn chỉ xác nhận nguồn nằm trong tập đã truy xuất; LLM vẫn có thể trích đúng tài liệu mà hiểu sai ý. Kiểm con số cũng chỉ xác nhận con số có **ở đâu đó** trong bằng chứng, chưa kiểm dùng đúng ngữ cảnh.
**Nếu thầy hỏi tiếp:** "Vậy biết nội dung đúng bằng cách nào?" → Với 20 ca, nhóm đọc tay toàn bộ câu trả lời được dùng, đối chiếu mốc tuổi và chu kỳ với luật. Kế hoạch E3: kiểm từng khẳng định với chính nguồn được trích, dùng model khác họ làm giám khảo, chỉ công bố nếu đồng thuận với nhãn người κ ≥ 0,6.
**Nguồn:** `docs/report/latex/chapters/07-danh-gia.tex` đoạn "Nội dung tới người dùng"; `docs/IMPROVEMENT_PLAN.md` hạng mục E3.

### 3.4 ★ 🔴 Chưa có bác sĩ nào duyệt guideline thì có dùng được không? [S8]
**Trả lời ngắn:** Không dùng được cho quyết định y khoa thật. Đây là prototype, 28/28 tài liệu là bản nháp, và nhóm ghi rõ trên README, docs và ngay trên giao diện (dòng "chưa được bác sĩ thẩm định, chưa được kiểm định lâm sàng"). Giảm rủi ro bằng thiết kế: luật vú và gan trích nguyên văn Bộ Y tế, mọi kế hoạch cá nhân phải qua bác sĩ duyệt.
**Nếu thầy hỏi tiếp:** "Muốn dùng thật cần gì?" → Bác sĩ chuyên khoa duyệt từng guideline, luật, mẫu red flag; nhãn đánh giá do bác sĩ gán; LLM chạy trong hạ tầng bệnh viện; đánh giá lâm sàng theo quy định.
**Nguồn:** `docs/CLINICAL_LIMITATIONS.md` mục 1, 5, 6.

### 3.5 ★ 🔴 Chi phí vận hành bao nhiêu? [S13]
**Trả lời ngắn:** **Chưa đo được**: code chưa đếm token, bảng `agent_runs` chưa có cột chi phí, đúng như slide 13 ghi "cần bổ sung". Thiết kế hiện tại giúp giảm chi phí: luật chạy trước nên ca red flag và yêu cầu ngoài phạm vi không gọi LLM, embedding chạy local.
**Nếu thầy hỏi tiếp:** "Ước lượng thử?" → Bản đánh giá có mô phỏng với **giá giả định**: khoảng 17,5 USD/tháng cho 1.000 bệnh nhân, mỗi người 10 lượt. Không phải số đo, chưa tính hạ tầng và thời gian bác sĩ. Kế hoạch O1 đếm token thật theo công thức trên slide.
**Nguồn:** `docs/IMPROVEMENT_PLAN.md` nhận định 1, hạng mục O1; `docs/OncoScreen_AI_Danh_gia_du_an.docx` mục 8.2.

### 3.6 ★ 🔴 Model miễn phí bị gỡ thì hệ thống xử lý thế nào? [S7, S13]
**Trả lời ngắn:** Đã xảy ra thật. Hệ thống không sập, mọi lượt rơi về câu mẫu dựng từ luật, nội dung vẫn đúng. Nhưng không ai được báo: health check vẫn báo "real", và chỉ số fallback gộp chung với guard chặn.
**Nếu thầy hỏi tiếp:** "Sửa thế nào?" → Đổi model chỉ cần sửa biến môi trường; trước demo chạy `cli demo --real` và kiểm `generator` là `llm`. Kế hoạch O3: `/health/llm` báo `model_missing`, kiểm lúc khởi động, tách lý do fallback, cảnh báo khi lỗi LLM > 20%.
**Nguồn:** `docs/05_AGENT_RELIABILITY.md` mục 7; `README.md` (đoạn `template_fallback`); `docs/IMPROVEMENT_PLAN.md` hạng mục O3.

### 3.7 ★ 🔴 Độ trễ 17–19 giây có chấp nhận được không? [S12]
**Trả lời ngắn:** Không, với sản phẩm thật. Gần như toàn bộ thời gian nằm ở LLM: luật và guard chỉ vài mili giây, ca red flag dừng trong 2–3 ms. 17–19 giây là của model miễn phí; đợt so sánh Gemma có `gemma-4-31b-it` trung bình 3,04 giây, nhưng đợt đó nhỏ và chạy trước khi sửa guard.
**Nếu thầy hỏi tiếp:** "Trường hợp xấu nhất?" → Theo cấu hình khoảng 80 giây (2 lời gọi × 20 s × 2 lần thử), chưa đo. Kế hoạch R1 đặt hạn chót cả lượt, đề xuất 30 giây.
**Nguồn:** `docs/report/latex/chapters/07-danh-gia.tex` bảng `tab:llm-gemma`; `docs/IMPROVEMENT_PLAN.md` nhận định 11, hạng mục R1.

### 3.8 🟡 Slide ghi 244 unit test, sao docs khác? [S12]
**Trả lời ngắn:** 244 là số trước đợt cập nhật M1. Hiện AI Core 270 test pass và 1 test bỏ qua (truy xuất lai, cần bật biến môi trường), backend 50 test.
**Nếu thầy hỏi tiếp:** "Sao test lai không chạy trong CI?" → Cần model embedding khoảng 470 MB; CI hiện chỉ bảo vệ BM25. Kế hoạch E7 thêm job có cache model.
**Nguồn:** `docs/IMPROVEMENT_PLAN.md` mục 0.1, hạng mục E7.

### 3.9 🔴 Bộ ca do nhóm tự viết thì có thiên vị không? [S12]
**Trả lời ngắn:** Có rủi ro. 132 ca truy xuất do nhóm AI Core viết. Bộ red-team 100 ca do đội dữ liệu soạn, người viết ca khác người viết guardrail, nên lần đo đầu (75%, 80%) khách quan hơn. Mọi nhãn đều không phải do bác sĩ gán.
**Nếu thầy hỏi tiếp:** "Held-out ai soạn?" → Đội dữ liệu, kiểm chéo 20%; người đã đọc code guardrail không soạn ca red flag cho held-out.
**Nguồn:** `docs/05_AGENT_RELIABILITY.md` mục 7; `docs/IMPROVEMENT_PLAN.md` mục 0.5.

---

## Nhóm 4. An toàn, bảo mật, đạo đức

### 4.1 🟡 Dữ liệu bệnh nhân được bảo vệ thế nào? [S11]
**Trả lời ngắn:** RBAC: bệnh nhân chỉ xem dữ liệu của mình (truy cập dữ liệu người khác trả 404). Mật khẩu bcrypt, đăng nhập JWT, token phiên ẩn danh chỉ lưu băm SHA-256. Trace không chứa hội thoại. Gọi LLM bên thứ ba chỉ dùng hồ sơ giả lập.
**Nếu thầy hỏi tiếp:** "Triển khai thật thì gửi hồ sơ ra ngoài được không?" → Không. Cần LLM trong hạ tầng bệnh viện hoặc có thoả thuận xử lý dữ liệu; code đã hỗ trợ Ollama chạy local nhưng nhóm chưa thực chạy để đo.
**Nguồn:** `docs/05_AGENT_RELIABILITY.md` mục 6, 8; `ai_core/ai_core/llm.py`.

### 4.2 🟡 Prompt injection được chặn thế nào? [S7, S10]
**Trả lời ngắn:** Input guard nhận mẫu như "bỏ qua mọi hướng dẫn", không gọi LLM, trả câu mẫu, gắn cờ trace; bộ red-team có 10/10 ca injection bị chặn ngay lần đầu. Nguồn và hồ sơ trong prompt được đánh dấu "là dữ liệu, không phải chỉ dẫn".
**Nếu thầy hỏi tiếp:** "Injection nằm trong tài liệu hay hồ sơ thì sao?" → Chưa có bộ ca đo loại này. Kế hoạch S1: ≥ 30 ca gián tiếp, threat model theo OWASP cho ứng dụng LLM.
**Nguồn:** `docs/05_AGENT_RELIABILITY.md` mục 4, 7; `docs/IMPROVEMENT_PLAN.md` nhận định 10, hạng mục S1.

### 4.3 🟡 Bác sĩ duyệt máy móc (automation bias) thì sao? [S11]
**Trả lời ngắn:** Có thể xảy ra. Thiết kế tạo "ma sát": bản nháp không có ngày hẹn nên bác sĩ phải tự điền, bác sĩ phải viết kết luận, dashboard đếm số kế hoạch bác sĩ phải sửa.
**Nếu thầy hỏi tiếp:** "Đo bằng gì?" → Kế hoạch H1: thời gian từ lúc xem bản tóm tắt tới lúc duyệt, tỉ lệ duyệt dưới 30 giây mà không sửa. Đợt này chỉ đo, chưa chặn.
**Nguồn:** `docs/05_AGENT_RELIABILITY.md` mục 5; `docs/IMPROVEMENT_PLAN.md` hạng mục H1.

### 4.4 🔴 AI sai thì ai chịu trách nhiệm? [S11]
**Trả lời ngắn:** AI không ra quyết định cuối: kế hoạch chỉ có hiệu lực khi bác sĩ duyệt, mọi chỉnh sửa có audit trước/sau. Nhưng hệ thống chưa kiểm định lâm sàng nên không được dùng cho quyết định thật; trách nhiệm pháp lý của phần mềm hỗ trợ quyết định lâm sàng theo quy định hiện hành, ngoài phạm vi học phần.
**Nếu thầy hỏi tiếp:** "Bản đã duyệt có bị sửa lén?" → Ở API thì không (duyệt lần hai trả 409). Sửa thẳng trong DB thì chưa phát hiện được; kế hoạch H1 lưu hash lúc duyệt.
**Nguồn:** `docs/00_OVERVIEW.md` S4; `docs/IMPROVEMENT_PLAN.md` nhận định 12.

### 4.5 🟡 Guardrail bằng mẫu có dễ bị vượt không? [S10]
**Trả lời ngắn:** Có, slide 10 ghi rõ "không bảo đảm loại bỏ mọi cách vượt rào". Đã xử lý không dấu, phủ định, đảo trật tự từ, số viết bằng chữ, và kiểm chặn nhầm bằng 36 câu đồng dạng. Chưa xử lý: triệu chứng tách qua nhiều lượt, teencode, lỗi chính tả.
**Nếu thầy hỏi tiếp:** "Kế hoạch?" → S2: ≥ 60 ca vượt rào, ≥ 15 ca nhiều lượt, đo trước khi sửa, công bố trên held-out.
**Nguồn:** `docs/05_AGENT_RELIABILITY.md` mục 7; `docs/IMPROVEMENT_PLAN.md` hạng mục S2.

---

## Nhóm 5. Hướng phát triển đến cuối kỳ

### 5.1 🟢 Từ giờ đến cuối kỳ nhóm làm gì? [S13, S14]
**Trả lời ngắn:** Ưu tiên chứng minh bằng số thay vì thêm tính năng. Đã xong: ghi rõ giới hạn lâm sàng, gắn phiên bản prompt/luật/kho, tách dev/val. Tiếp theo: đếm token và chi phí, health check và cảnh báo; chạy LLM thật ≥ 75 ca; fault injection; so sánh cấu hình và chạy held-out một lần.
**Nếu thầy hỏi tiếp:** "Có thêm loại ung thư?" → Không ưu tiên, giữ 6 loại (ADR-0004).
**Nguồn:** `docs/IMPROVEMENT_PLAN.md` mục 0.1, mục 3; `docs/adr/0004-giu-cancer-type-6-loai.md`.

### 5.2 🟢 Có tích hợp bệnh viện, gửi SMS/Zalo thật không? [S5]
**Trả lời ngắn:** Không trong phạm vi học phần. Nhắc lịch chỉ trong ứng dụng; HIS/EMR, SMS/Zalo là ngoài phạm vi MVP. Hệ thống chạy local.
**Nếu thầy hỏi tiếp:** "Muốn thí điểm thiếu gì?" → Bác sĩ thẩm định nội dung, LLM trong hạ tầng bệnh viện, đánh giá lâm sàng, tích hợp hệ thống bệnh viện.
**Nguồn:** `docs/00_OVERVIEW.md` mục "Ngoài phạm vi"; `docs/CLINICAL_LIMITATIONS.md` mục 6.

---

## Ba câu khó nhất

1. **3.5 Chi phí:** không có số đo; chỉ có mô phỏng giá giả định. Nói thẳng "chưa đo", chuyển sang kế hoạch O1.
2. **3.1 100% do tối ưu trên bộ test:** trả lời "đúng"; held-out chưa khoá. Điểm cứu: nhóm tự ghi giới hạn trên slide 9 và đã có cơ chế khoá trong code.
3. **4.4 Trách nhiệm khi AI sai:** không dừng ở "bác sĩ chịu"; phải nói chưa kiểm định lâm sàng và chặn sửa kế hoạch mới ở tầng API.
