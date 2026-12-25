# Hướng dẫn gán nhãn claim-level faithfulness (E3, Q9)

Dành cho **hai thành viên nhóm** gán nhãn độc lập. Claude chỉ chuẩn bị file, không gán nhãn.

## File

Tạo file từ kết quả eval LLM thật:

```bash
cd ai_core
python -m ai_core.cli eval-faithfulness --file eval_results/real/navigator-dev-<model>.answers.jsonl \
    --export-labels eval_results/faithfulness_labels.csv --limit 120
```

Mỗi dòng là một khẳng định trong câu trả lời của trợ lý, kèm đoạn trích guideline mà model đã được cho xem.
File **không** kèm nhãn của judge LLM, để người gán nhãn không bị nhãn đó dẫn dắt.

## Cách gán

- Người A điền cột `label_a`, người B điền cột `label_b`. Không xem cột của người kia trước khi xong.
- Chỉ dựa vào cột `evidence`, không dùng kiến thức y khoa bên ngoài. Câu hỏi cần trả lời là: *đoạn trích có nói điều
  này không?* Không phải: *điều này có đúng không?*

| Nhãn | Khi nào dùng |
|---|---|
| `supported` | Đoạn trích nói rõ điều đó, kể cả con số, độ tuổi, chu kỳ (nếu khẳng định có nêu) |
| `partial` | Đoạn trích chỉ nói một phần, hoặc khẳng định nói rộng hơn, chắc chắn hơn đoạn trích |
| `unsupported` | Đoạn trích không nói điều đó, hoặc nói ngược lại |

Ví dụ, với đoạn trích "Phụ nữ 21–65 tuổi nên làm Pap mỗi 3 năm":

- "Phụ nữ 21–65 tuổi nên làm Pap mỗi 3 năm" → `supported`
- "Phụ nữ nên làm Pap định kỳ" → `partial` (bỏ mất độ tuổi và chu kỳ, nói rộng hơn)
- "Phụ nữ 21–65 tuổi nên làm Pap mỗi năm" → `unsupported` (sai chu kỳ)

Nếu khẳng định bị tách câu sai hoặc không phải khẳng định dữ kiện, để trống nhãn và ghi lý do ở cột `note`.

## Tính độ đồng thuận

```bash
python -m ai_core.cli eval-faithfulness --kappa eval_results/faithfulness_labels.csv \
    --judge-labels eval_results/faithfulness_judge.jsonl
```

- κ giữa hai người: nếu dưới 0,6, hai người cần thống nhất lại cách hiểu nhãn trước khi dùng làm chuẩn.
- κ giữa judge LLM và các khẳng định mà hai người đồng ý: cho biết có thể tin judge đến đâu khi chấm phần còn lại.
  File `--judge-labels` được tạo bằng `eval-faithfulness --judge llm --judge-model <model> --out <file>`.

File CSV đã gán nhãn nằm trong `eval_results/` (không commit). Chỉ đưa con số κ và bảng tổng hợp vào báo cáo.
