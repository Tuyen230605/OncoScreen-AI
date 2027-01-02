# Tổng kết hoàn thiện báo cáo OncoScreen AI

PDF cuối cùng là [báo cáo A4 64 trang](latex/build/main.pdf). Biên dịch và kiểm chứng tài liệu tại bản mã nền `03076ed` với các thay đổi trong working tree hiện tại.

## Nội dung đã chỉnh

- Mô tả lại nhánh red-flag ở Navigator mức 3. Thêm hồi quy cho red-flag cùng yêu cầu ngoài phạm vi hoặc injection và lượt kế tiếp. Sửa điều kiện để yêu cầu đã bị nhận diện ngoài phạm vi không gọi LLM trích xuất. Đặt mức bảo vệ mặc định của backend và cấu hình mẫu là 3. Hai mức thấp vẫn có thể được mở bằng cấu hình dành cho demo nội bộ với dữ liệu giả lập.
- Đo lại truy xuất và ghi số ca đạt cùng mẫu số. Với RRF gốc, Hit@3 là 19/22 và Top-1 là 5/5 vì chỉ năm ca có nhãn Top-1. RRF có trọng số và BM25 đạt Hit@3 22/22. Độ phủ từ khóa lần lượt là 105/108 và 103/108, trung bình 58,7 ms và 14,6 ms trong lần đo này.
- Đối chiếu hồi quy trên 86 ca Navigator giữa BM25 và hybrid khi tắt LLM. Cả hai phát hiện 35/35 ca có nhãn red-flag, không cảnh báo nhầm trên 51 ca có nhãn âm. Giữ số lần đo đầu và phép đo lại của red-team. Phép đo mới trên Navigator hồi quy v1 còn một ca gợi ý không khớp nhãn, được lưu nguyên trong JSON.
- Bổ sung ERD, graph Copilot, câu hỏi đánh giá, phần trích dẫn và faithfulness, bảng mục tiêu M1–M7, hướng tái lập. Phụ lục C ghi thêm phần báo cáo mỗi thành viên phụ trách và tỷ lệ đóng góp mới (36,6/30,0/33,3); đã bỏ kịch bản trình bày 10 phút.
- Bổ sung rubric chấm trải nghiệm theo nhu cầu, độ dễ hiểu, bước tiếp theo, căn cứ và cách giao tiếp. Rubric cho phép nhiều đáp án phù hợp. Kiểm tra an toàn được ghi riêng, không cộng bù bằng điểm diễn đạt.
- Sửa lỗi LaTeX `Misplaced \noalign` trong generator và chỗ nạp bảng. Các hàng được định nghĩa trong macro bên ngoài `tabularx`, giữ nguyên nội dung và dấu kết thúc hàng. Macro kết quả lấy số liệu từ JSON và được nạp trong preamble qua `meta.tex`. Chỉnh chiều rộng và cách ngắt dòng để loại cảnh báo tràn; sắp lại bảng, biểu đồ sau khi xem bản render.

## Tệp và thực nghiệm

| Tệp hoặc thư mục | Nội dung |
|---|---|
| `docs/report/latex/main.tex`, `meta.tex`, `titlepage.tex`, `references.bib` và `chapters/*.tex` | Báo cáo, phụ lục, tham khảo và cấu hình LaTeX |
| `docs/report/latex/generated/*.tex`, `docs/report/render_eval.py` | Bảng, biểu đồ và macro sinh từ JSON |
| `docs/report/results/offline-evaluation.json` | Bốn cấu hình truy xuất, hai pipeline offline, red-team, guard đầu ra, relevance và bộ hồi quy 59 ca |
| `docs/report/results/historical-summary.json` | Bảng tổng hợp lịch sử với ghi chú nguồn và giới hạn của log |
| `ai_core/scripts/report_eval.py`, `ai_core/ai_core/evaluation.py` | Runner offline và kết quả truy xuất theo ca |
| `ai_core/ai_core/agents/navigator.py`, `ai_core/tests/test_navigator.py` | Điều kiện LLM intake và kiểm thử red-flag |
| `backend/app/config.py`, `backend/tests/test_config.py`, `backend/tests/test_navigator.py`, `.env.example` | Mặc định backend và kiểm thử chế độ có guard |
| `docs/report/REPORT_AUDIT.md` | Bằng chứng, sai lệch và điều kiện xác nhận từng mục |

## Xác minh và giới hạn

- AI Core 931 đạt, 1 bỏ qua. Backend 100 đạt. Puppeteer 4/4 với Next.js production build. Ruff đạt. Các phép kiểm này dùng dữ liệu giả lập; bộ test và lần đo offline tắt Langfuse.
- Sinh lại tệp LaTeX từ JSON, xác nhận số cột và kết thúc hàng. `make report` dùng latexmk và trả mã 0. Log đích `latex/build/main.log` không có lỗi điều khiển, tham chiếu hoặc trích dẫn, và không báo hộp bị tràn. Các trang có bảng và biểu đồ được render để đọc hình và kiểm bố cục.
- Các thành viên đã chạy thử chéo nội bộ; chưa lưu điểm từng ca nên báo cáo chỉ ghi kết quả định tính. Mục 7.6 có kết quả so sánh bốn kiến trúc trên 142 ca với `google:gemini-3.1-flash-lite` (`ai_core/scripts/report_architecture.py`, dữ liệu ở `results/architecture-comparison.json`). Phép đo LLM lịch sử và replay được giữ theo các nguồn đã lưu.
- Chưa benchmark LLM cục bộ vì NVIDIA driver không khả dụng trong môi trường đo. Chưa có thẩm định lâm sàng, chấm hai người cho Copilot/faithfulness hay đo trải nghiệm người dùng. Hình giao diện dùng các ảnh minh họa đã có trong báo cáo.
