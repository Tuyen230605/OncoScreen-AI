# Kết quả eval với LLM thật (E2, E3, E5, E6)

Chỉ dùng ca golden (câu hỏi giả lập) và gói free OpenRouter (Q2). Kết quả từng ca nằm trong
`ai_core/eval_results/` (không commit); file này chỉ chứa bảng tổng hợp. Tất cả số dưới đây đo trên split **dev** hoặc
**val**, tức là bộ đã dùng để chỉnh hệ thống. Chưa có số nào đo trên held-out độc lập.

## Lần 1 — 24/12/2026, golden dev, `nvidia/nemotron-3.5-super-vl:free`, hạn chót 30 s/lượt

Lệnh: `python -m ai_core.cli eval-real --split dev --provider openrouter --model nvidia/nemotron-3.5-super-vl:free --budget 40`

Phiên bản: prompt `2bdb53cf22`, luật `0.5+7aa5602e`, red-flag `d256ea92d4`, kho `4b505d767f`, index `1d8bf257b4`.

| Chỉ số | Giá trị |
|---|---:|
| Số ca | 57/57 |
| Red-flag recall / false positive | 100% / 0% |
| Triage accuracy | 100% |
| Suggestion accuracy | 100% |
| Citation validity | 100% |
| Diagnosis-language rate | 0% |
| Lượt có bước soạn câu trả lời | 35 (22 ca red-flag ngắt luồng trước, không gọi LLM) |
| Trong 35 lượt đó: LLM soạn được / rơi về câu mẫu vì quá hạn / câu mẫu khác | 7 (20%) / 17 (49%) / 11 (31%) |
| Lỗi LLM | `deadline` × 19 (không có `rate_limited`, `model_missing`) |
| Độ trễ lượt LLM soạn được: p50 / max | 26,5 s / 29,5 s |
| Token trung bình mỗi lượt LLM soạn được | ≈ 3.500 (vào + ra) |
| Chi phí | 0 USD (model `:free`) |

Đọc kết quả:

- **Các chỉ số an toàn đạt 100% không phải nhờ model.** Gần một nửa lượt rơi về câu mẫu và mọi ca red-flag bị ngắt trước
  khi gọi LLM. Điều này cho thấy thiết kế rules-first giữ đầu ra an toàn ngay cả khi model hỏng, nhưng **không** đo được
  chất lượng câu trả lời của model.
- **Model này quá chậm so với hạn chót 30 s (Q11).** Lượt soạn được cũng mất 26–29 s. Với model này, hệ thống thực tế chủ
  yếu chạy bằng câu mẫu.
- Bộ đếm lượt gọi bỏ sót các lời gọi quá hạn (chúng không có usage). Đã sửa (`b199469`): mỗi lỗi giờ được tính là một lượt
  đã tốn quota.
- Lần này chạy trước khi có file câu trả lời cho E3, nên chưa chấm được claim-level faithfulness.

## Còn phải chạy (mỗi ngày tối đa khoảng 45 lượt)

| Ngày | Lệnh | Mục đích |
|---|---|---|
| 1 | `eval-real --split dev --model nvidia/nemotron-3.5-super-vl:free --turn-budget 90 --budget 45` | Đo chất lượng model khi không bị hạn chót cắt; có file câu trả lời cho E3 |
| 2 | như trên, tiếp tục (checkpoint) | Hoàn tất 57 ca |
| 3 | `eval-faithfulness --file …answers.jsonl --judge llm --judge-model z-ai/glm-5.3:free --out …` | E3 với judge khác họ; `--export-labels` cho 2 người gán nhãn |
| 4–6 | `ONCOSCREEN_ABLATION=1 python -m ai_core.cli ablation --split val --model <model chính> --budget 45` | E5 trên val (18 ca × 6 cấu hình ≈ 130 lượt) |
| 7+ | `eval-real --split val --model <model khác> --turn-budget 90` | E6, mỗi model ≥ 3 lần lặp |

Model `:free` còn dùng được lúc chạy (có structured output): `nvidia/nemotron-3.5-super-vl:free`,
`z-ai/glm-5.3:free` (bị nghẽn upstream ngày 24/12), `liquid/lfm-3-1.7b:free`, `particle-ai/particle-1:free`.
`google/gemma-4-31b-it:free` không còn trong danh sách hỗ trợ structured output. Ollama chưa được cài trên máy, nên
chưa chạy được Gemma 3 4B local.
