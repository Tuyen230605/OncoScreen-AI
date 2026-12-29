# CLAUDE.md — hướng dẫn cho AI coding assistant làm việc trong repo này

- Đọc `docs/00_OVERVIEW.md` trước khi làm bất cứ gì.
- Repo chia 3 khối độc lập: `ai_core/`, `backend/`, `frontend/`. Chỉ sửa trong khối được yêu cầu.
- **Contract là bất biến trừ khi được yêu cầu rõ**: `docs/protocols/API_CONTRACT.md`, `docs/protocols/AI_CORE_CONTRACT.md`,
  `ai_core/ai_core/schemas.py`, `frontend/src/types/api.ts`. Sửa contract → phải cập nhật đồng bộ cả 3 nơi + docs.
- Ràng buộc an toàn y tế (không được vi phạm khi viết prompt/code): AI không chẩn đoán, không diễn giải kết quả xét nghiệm,
  red-flag → ngắt luồng, mọi kết quả cuối phải qua bác sĩ duyệt, luôn kèm disclaimer.
  Ngoại lệ có chủ đích (dự án học phần): Navigator có **mức độ chắc chắn 1–3** (`ai_core/ai_core/certainty.py`): 1 LLM thuần
  (chỉ system prompt), 2 thêm tìm kết hợp, 3 đầy đủ (luật tầm soát + guardrail). Mức 1–2 tắt guardrail để đo phần cải thiện;
  bộ kiểm tra vẫn chạy ở chế độ quan sát (ghi vi phạm vào trace, không chặn). Mặc định luôn là 3; UI phải hiện cảnh báo khi
  mức < 3; disclaimer vẫn hiển thị; triển khai thật khoá bằng `NAVIGATOR_MIN_CERTAINTY_LEVEL=3`. Mọi luồng khác (Copilot,
  hỏi đáp kế hoạch, HITL) không có ngoại lệ.
- Python: ruff + type hints + pydantic v2. TS: strict mode. Test đặt cạnh module (`tests/`).
- Ngôn ngữ giao diện & nội dung y tế: tiếng Việt. Code/identifier: tiếng Anh.
