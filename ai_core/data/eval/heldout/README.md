# Held-out (E1, `docs/IMPROVEMENT_PLAN.md`)

Bộ ca **chưa ai trong nhóm AI Core dùng để chỉnh hệ thống**, do người không viết guardrail soạn. Mỗi file được khoá bằng
sha256 trong `LOCK.json`; CI (`tests/test_eval_splits.py`) fail nếu file bị sửa hoặc có file chưa khoá.

- Thêm file: đội dữ liệu đặt file vào đây rồi chạy `python scripts/lock_heldout.py --add <file>:<suite> --author "…" --confirm`.
  Suite: `navigator | retrieval | guardrail | redteam | hallucination | eligibility`. Ứng viên đang chờ duyệt nằm ở `../staging/`.
- Chạy: `python -m ai_core.cli <lệnh eval> --split heldout --i-understand-heldout`. Mỗi lần chạy tự ghi vào
  `docs/eval/HELDOUT_LOG.md`; số lần chạy được công bố trong báo cáo.
- **Không** sửa hệ thống theo từng ca held-out. Nếu buộc phải sửa vì lỗi an toàn: ca đó chuyển sang dev, đội dữ liệu soạn
  ca thay thế trong file mới, ghi lý do vào `HELDOUT_LOG.md`.
- Không sửa file đã khoá. Sửa = held-out đó mất giá trị.
