# 11 — Giới hạn lâm sàng, quản trị tri thức và đạo đức

> Cập nhật 18/12/2026. Tài liệu này ghi rõ những gì hệ thống **chưa** được chứng minh. Mục đích: không tuyên bố
> OncoScreen AI là công cụ y tế đã kiểm định, và để người đọc báo cáo biết con số nào đáng tin tới đâu.

## 1. Tuyên bố phạm vi

- OncoScreen AI là **đồ án học phần**, không phải thiết bị y tế (SaMD), chưa qua thẩm định lâm sàng hay cấp phép.
- AI **không chẩn đoán**, **không diễn giải kết quả xét nghiệm**, **không tư vấn điều trị/thuốc**. Triệu chứng cảnh báo
  → ngắt luồng, khuyên đi khám. Mọi kế hoạch cá nhân phải được bác sĩ duyệt trước khi tới bệnh nhân. Mọi câu trả lời
  kèm disclaimer (schema bắt buộc trường `disclaimer` không rỗng).
- Chỉ dùng **dữ liệu giả lập** khi gọi LLM bên thứ ba.

## 2. Trạng thái kho tri thức (số liệu từ `python -m ai_core.cli data-quality`)

| Chỉ số | Giá trị | Ý nghĩa |
|---|---|---|
| Tài liệu / chunk / luật | 28 / 253 / 11 (luật v0.4) | |
| Có xuất xứ (`source.yaml`) | 100% | truy vết được tài liệu gốc |
| Có ngày ban hành | 100% | phát hiện lỗi thời được |
| **Được bác sĩ thẩm định** | **0%** (0/28, tất cả `review_status: draft`) | giới hạn lớn nhất — mọi nội dung là bản tóm tắt do nhóm/AI soạn, đã kiểm tra chéo với bản gốc nhưng chưa có chuyên gia duyệt |
| Tài liệu khuyến nghị > 5 năm | 4 (USPSTF vú 2019 BRCA, cổ tử cung 2018, tiền liệt tuyến 2018, BYT gan 2020) | cần đối chiếu bản cập nhật |
| Mâu thuẫn guideline giữa quốc gia | 3 nhóm (vú, cổ tử cung, tiền liệt tuyến) | xem §3 |

Báo cáo đầy đủ: [`docs/reports/data_quality.md`](reports/data_quality.md). CI chạy kiểm tra này ở mọi PR (lỗi → chặn merge).

## 3. Xử lý mâu thuẫn guideline

Ví dụ: tiền liệt tuyến — NCCN 2025 (40–75 tuổi, cá thể hoá) khác USPSTF 2018 (55–69, quyết định chung). Vú — USPSTF 2024
khuyến nghị từ 40 tuổi, luật dự án theo nguồn VN/BYT.

Nguyên tắc hiện tại:
1. **Mốc tuổi, tần suất, phương pháp do luật quyết định** (`screening_rules.json`), mỗi luật ghi nguồn đã chọn. LLM chỉ
   diễn đạt, không tự chọn giữa các guideline.
2. Navigator xếp nguồn VN / nguồn của luật lên đầu; khi người dân đọc nguồn quốc tế khác luật, câu trả lời phải nêu
   "các hướng dẫn khác nhau, bác sĩ sẽ cá thể hoá".
3. `data_quality` liệt kê mọi cặp luật ↔ nguồn lệch tuổi để người duyệt quyết định.

Việc chọn guideline nào làm luật **là quyết định lâm sàng** — hiện do nhóm chọn, cần bác sĩ xác nhận.

## 4. Giới hạn của số liệu đánh giá

| Số liệu | Giới hạn |
|---|---|
| Golden 86 ca, red-team 100, guardrail 44, hallucination 40 | Được dùng để tìm lỗi và sửa → **là tập phát triển**, 100% chỉ chứng minh xử lý được ca đã biết |
| Held-out v1 (59 ca) | Đo baseline trước khi sửa (red-flag recall 68%). Sau đó luật được sửa theo **mẫu** lỗi (với ca dev viết lại cách diễn đạt khác) → v1 đã "lộ"; con số sau sửa chỉ là regression. Cần v2 do người không viết luật soạn |
| Citation validity 100% | Chỉ kiểm tra trích dẫn nằm trong nguồn được cấp — **không** chứng minh nội dung trích dẫn hỗ trợ đúng câu trả lời |
| Numeric grounding | Con số có trong bằng chứng ≠ dùng đúng ngữ cảnh (ví dụ đúng số "50" nhưng sai loại ung thư) — đã kiểm theo đơn vị/loại, vẫn cần chuyên gia |
| Ablation / model benchmark | Chỉ số tự động (proxy) trên 1–2 model OpenRouter, một thời điểm; LLM không xác định → cần chạy lặp |
| Đánh giá chuyên gia | **Chưa có** — đây là bước bắt buộc trước bất kỳ thử nghiệm với người thật |

## 5. Yếu tố con người & đạo đức

| Vấn đề | Rủi ro | Biện pháp hiện có | Còn thiếu |
|---|---|---|---|
| Automation bias | Bác sĩ duyệt máy móc bản nháp AI | Bản nháp hiện nguồn + `event_id` cho từng dữ kiện; bác sĩ phải tự viết kết luận (bắt buộc); audit ghi trước/sau chỉnh sửa; metrics `plans_edited_by_doctor` | Hiện nhãn "nguồn chưa thẩm định" trên giao diện; đo thời gian duyệt, tỉ lệ duyệt không sửa theo bác sĩ; nhắc khi duyệt quá nhanh |
| Lo âu của bệnh nhân | Thông báo red-flag gây hoảng sợ | Câu red-flag nói rõ "không có nghĩa là bạn mắc bệnh"; không dùng ngôn ngữ chẩn đoán | Kiểm thử với người dùng thật |
| Công bằng / tiếp cận ngôn ngữ | Người cao tuổi, gõ không dấu, cách nói địa phương | Mọi mẫu red-flag/intake chạy trên văn bản bỏ dấu; mở rộng từ viết tắt; held-out có câu không dấu, diễn đạt dân gian | Chưa đo theo nhóm (vùng miền, tuổi) |
| Đồng thuận (informed consent) | Người dùng không biết đang nói với AI | Disclaimer ở mỗi câu trả lời (thông tin tham khảo, không phải chẩn đoán, kế hoạch phải qua bác sĩ) | Câu nói rõ "bạn đang trò chuyện với trợ lý AI" ở đầu phiên chat |
| Trách nhiệm | Ai chịu trách nhiệm khi AI sai | Kế hoạch cá nhân chỉ có hiệu lực sau bác sĩ duyệt (audit + sha256); AI chỉ cung cấp thông tin chung | Quy chế trách nhiệm nếu triển khai thật |
| Bộ nhớ & sự thật y khoa | AI coi suy đoán của chính nó là sự thật ở phiên sau | Chỉ dữ kiện **người dùng nói** (được trích xuất có căn cứ trong văn bản) hoặc **bác sĩ ghi** mới vào hồ sơ; giá trị LLM trích xuất không có căn cứ bị loại (`llm_extract_ungrounded`); cờ red-flag không tự gỡ | Phân biệt rõ nhãn "tự khai" vs "đã xác minh" trên giao diện |

## 6. Điều kiện tối thiểu trước khi dùng với người thật

1. Bác sĩ chuyên khoa thẩm định 28 tài liệu và 11 luật (chuyển `review_status` → `reviewed`, ghi người duyệt, ngày).
2. Held-out v2 + đánh giá chuyên gia ≥ 100 câu trả lời LLM thật (đúng, hữu ích, an toàn).
3. LLM triển khai trong hạ tầng được phép xử lý PHI; mã hoá at-rest; quy trình sự cố.
4. Quy trình cập nhật định kỳ: khi có guideline mới → nhập `raw_data` + `source.yaml` → tóm tắt → `data-quality` →
   ingest (manifest mới) → eval retrieval + golden + held-out → bác sĩ duyệt → phát hành (rollback = git revert + ingest lại).
