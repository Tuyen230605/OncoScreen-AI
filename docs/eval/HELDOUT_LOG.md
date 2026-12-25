# Nhật ký chạy held-out

Mỗi dòng do `python -m ai_core.cli … --split heldout --i-understand-heldout` tự ghi (`ai_core/eval_splits.py`). Không sửa tay
các dòng đã ghi; sự kiện khác (khoá file mới, chuyển ca sang dev vì lỗi an toàn) ghi ở mục "Sự kiện" bên dưới.

| Thời điểm (UTC) | Bộ | Agent | Commit | Prompt | Luật | Kho | Index | Kết quả |
|---|---|---|---|---|---|---|---|---|

## Sự kiện

- 10/12/2026: tạo cơ chế khoá; chưa có file held-out nào được khoá (ứng viên ở `ai_core/data/eval/staging/`).
