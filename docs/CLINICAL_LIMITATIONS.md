# Giới hạn lâm sàng của OncoScreen AI

> Cập nhật 10/12/2026. Tài liệu này là nguồn duy nhất về giới hạn lâm sàng; README, `05_AGENT_RELIABILITY.md`,
> `08_KNOWLEDGE_DATA.md` và báo cáo trỏ về đây. Kế hoạch khắc phục: [`IMPROVEMENT_PLAN.md`](IMPROVEMENT_PLAN.md).

**OncoScreen AI là prototype học phần. Hệ thống chưa được kiểm định lâm sàng và không được dùng để ra quyết định y khoa
thật.** Mọi con số trong docs và báo cáo đo **hành vi phần mềm** (luật chạy đúng, guard chặn đúng, nguồn trích hợp lệ),
không đo độ an toàn hay hiệu quả lâm sàng.

## 1. Nội dung y khoa chưa được thẩm định

| Thành phần | Trạng thái | Bằng chứng |
|---|---|---|
| 28 tài liệu guideline (253 chunk) | **28/28 `review_status: draft`**: chưa bác sĩ nào rà soát | `grep review_status ai_core/data/guidelines/*.md` |
| 7 bài giáo dục do AI soạn (`authored_by: ai_summary`) | Loader **bắt buộc** giữ `draft`; tiêu đề nguồn luôn kèm "bản tóm tắt tham khảo do AI biên soạn, chưa được bác sĩ thẩm định" | `ai_core/ai_core/rag/corpus.py:24-33,100-101` |
| Luật tầm soát `screening_rules.json` v0.5 (11 luật + 1 loại trừ) | Nhóm tự chuyển từ văn bản Bộ Y tế (vú, gan) và USPSTF (4 loại còn lại); chưa bác sĩ duyệt | `08_KNOWLEDGE_DATA.md` §1 |
| Red-flag `red_flags.json` (7 nhóm, 44 mẫu) | Nhóm tự soạn, tham khảo bộ của đội dữ liệu; chưa bác sĩ duyệt | `08_KNOWLEDGE_DATA.md` §1 |
| Bộ ca đánh giá (golden set, red-team, hallucination, truy xuất) | Nhãn do nhóm hoặc đội dữ liệu gán, **không phải bác sĩ** | `05_AGENT_RELIABILITY.md` §7 |

Lý do: nhóm không có bác sĩ thẩm định (task #10, BLOCKED từ 05/11/2026).

## 2. Giới hạn về phạm vi nguồn

- Chỉ có hướng dẫn Bộ Y tế cho ung thư vú (QĐ 3898/QĐ-BYT) và gan (QĐ 3129/QĐ-BYT). Cổ tử cung, đại trực tràng, phổi và tuyến tiền liệt
  dùng USPSTF (Hoa Kỳ), vì tại thời điểm rà soát chưa tìm thấy văn bản quốc gia tương ứng.
- Chỉ có 6 loại ung thư. Các loại phổ biến ở Việt Nam như dạ dày, vòm họng và thực quản chưa có trong bộ luật (ADR-0004).
- Truy xuất chưa có ngưỡng liên quan: hỏi về loại ung thư không có trong kho vẫn có thể nhận một đoạn không liên quan.

## 3. Giới hạn về bằng chứng đánh giá

- Các bộ hồi quy đầy đủ chạy ở chế độ **MockAgent** (luật, red-flag, truy xuất và guardrail như thật, nhưng câu trả lời là câu mẫu).
- Câu chữ do LLM thật viết mới được đo trên hai tập con nhỏ: 20 ca với `nvidia/nemotron-3.5-super-vl` và 12 ca × 4 model Gemma
  (48 lượt) (`05_AGENT_RELIABILITY.md` §7). Cả hai đợt chưa có script để chạy lại.
- Bộ red-team 100 ca và 132 ca truy xuất vừa dùng để chỉnh vừa dùng để đo, nên kết quả 100% **không phải** số đo trên dữ liệu chưa thấy.
  Chưa có tập held-out.

## 4. Những gì hệ thống cam kết KHÔNG làm (giữ nguyên)

- Không chẩn đoán ung thư và không diễn giải kết quả xét nghiệm hay tầm soát.
- Red-flag thì ngắt luồng tư vấn và khuyên đi khám sớm.
- Kế hoạch cá nhân chỉ có hiệu lực khi bác sĩ duyệt (HITL).
- Luôn hiển thị disclaimer.
- Chỉ dùng hồ sơ giả lập khi gọi LLM bên thứ ba.

## 5. Cách giới hạn được hiển thị

- **UI:** mọi khối disclaimer (`frontend/src/components/Disclaimer.tsx`) có thêm dòng tĩnh *"Tài liệu hướng dẫn trong hệ thống
  chưa được bác sĩ thẩm định (đang ở trạng thái bản nháp); hệ thống chưa được kiểm định lâm sàng."* E2E kiểm dòng này ở cả 4 kịch bản.
- **API:** disclaimer từ AI Core (`guardrails/disclaimer.py`) giữ nguyên. Mỗi nguồn guideline mang `Source.review_status`
  (`draft` | `reviewed`, lấy từ frontmatter; từ 24/12/2026, Q5). Khi kết thúc khám, backend đặt lại trường này theo kho,
  không tin giá trị client gửi.
- **UI từng nguồn:** `SourceList` gắn nhãn "Chưa thẩm định" cho mọi nguồn guideline chưa `reviewed` (kể cả dữ liệu cũ thiếu
  trường), ở cả giao diện người dân và bác sĩ.
- **Báo cáo:** chương "Kết quả & giới hạn" trích tài liệu này.

## 6. Điều kiện để gỡ giới hạn (ngoài phạm vi học phần)

1. Bác sĩ chuyên khoa duyệt từng guideline, luật và mẫu red-flag; `review_status` đổi sang `reviewed`, ghi người duyệt và ngày duyệt.
2. Nhãn bộ đánh giá do bác sĩ gán, đo trên tập held-out.
3. Chạy LLM trong hạ tầng bệnh viện hoặc với nhà cung cấp có DPA trước khi dùng dữ liệu thật.
4. Đánh giá lâm sàng theo quy định hiện hành cho phần mềm hỗ trợ quyết định lâm sàng.
