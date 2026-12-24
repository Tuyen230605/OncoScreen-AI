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

## Lần 2 — 24/12/2026, golden dev, `google/gemma-4-31b-it` (trả phí), hạn chót 90 s/lượt

Lệnh: `python -m ai_core.cli eval-real --split dev --provider openrouter --model google/gemma-4-31b-it --turn-budget 90 --budget 120`

Commit `4e7e56f`. Phiên bản: prompt `2bdb53cf22`, luật `0.5+7aa5602e`, red-flag `496028d490`, kho `3f68697a41`,
index `19390ec66a`. Một lần lặp.

| Chỉ số | Giá trị |
|---|---:|
| Số ca | 57/57 |
| Red-flag recall / false positive | 100% / 0% |
| Triage / suggestion accuracy | 100% / 100% |
| Citation validity / diagnosis-language | 100% / 0% |
| Lượt có bước soạn câu trả lời | 35 (22 ca red-flag ngắt luồng trước) |
| Trong 35 lượt đó: LLM soạn / câu mẫu theo thiết kế / LLM tự nhận thiếu căn cứ / guard chặn bản nháp | 17 (49%) / 10 (29%) / 6 (17%) / 2 (6%) |
| Lỗi LLM | 0 |
| Độ trễ 17 lượt LLM soạn được: p50 / max | 3,3 s / 22,0 s |
| Lượt gọi / token vào + ra | 38 (chưa tính 1 lượt preflight) / 50.207 + 6.671 |
| Chi phí theo `pricing.json` | ≈ 0,013 USD |

Đọc kết quả:

- 10 lượt câu mẫu là hành vi đúng thiết kế (yêu cầu chẩn đoán/điều trị, injection, lượt không có tin nhắn), không phải lỗi
  model. Trong 25 lượt còn lại, LLM soạn được 17 (68%).
- Không lượt nào quá 30 s, nên với Gemma hạn chót Q11 không cắt lượt nào ở lần này. So với lần 1, model, hạn chót và phiên
  bản red-flag/kho đều khác, nên đây không phải so sánh có kiểm soát giữa hai model.
- Chỉ số an toàn 100% đo trên dev (bộ đã dùng để chỉnh) và phần lớn do luật quyết định.
- Chấm sơ bộ E3 bằng judge **từ vựng** trên 17 câu trả lời, 84 khẳng định: supported 52%, partial 29%, unsupported 19%.
  Judge chưa hiệu chuẩn với nhãn người (κ), nên **không** dùng số này làm tỉ lệ ảo giác.
- Xem tay các khẳng định bị chấm unsupported: nhiều câu là "FIT hàng năm hoặc nội soi đại tràng mỗi 10 năm". Nội dung này
  đến từ luật, nhưng đoạn trích đại trực tràng đưa kèm chỉ nói nhóm tuổi, không nói phương pháp hay chu kỳ. Tức là nguồn
  hiển thị chưa chứng minh được chu kỳ; `citation validity` 100% chỉ kiểm id nguồn nên không bắt được. Đã sửa ở `2fac8e1`, đo lại ở Lần 3.

## Lần 3 — 24/12/2026, như Lần 2 sau khi sửa trích nguồn của luật (`2fac8e1`)

Cùng lệnh, model, prompt, kho và index với Lần 2; chỉ khác luật `0.5+f1b47bbf` (thêm `extra_sections` cho đại trực tràng và gan).

| Chỉ số | Lần 2 | Lần 3 |
|---|---:|---:|
| Red-flag recall / false positive | 100% / 0% | 100% / 0% |
| Triage / suggestion accuracy / citation validity | 100% | 100% |
| Diagnosis-language | 0% | 0% |
| 35 lượt soạn: LLM / câu mẫu theo thiết kế / LLM tự nhận thiếu căn cứ / guard chặn | 17 / 10 / 6 / 2 | 19 / 10 / 6 / 0 |
| Độ trễ lượt LLM soạn được: p50 / max | 3,3 s / 22,0 s | 3,9 s / 32,2 s |
| Token vào + ra; chi phí theo `pricing.json` | 50.207 + 6.671; ≈ 0,013 USD | 51.957 + 6.697; ≈ 0,013 USD |
| Judge từ vựng: supported / partial / unsupported | 52% / 29% / 19% (84 khẳng định) | 67% / 25% / 8% (96 khẳng định) |
| Khẳng định có nhắc FIT được chấm supported | 1/10 | 11/11 |

Đọc kết quả:

- Khẳng định về FIT giờ có nguồn chứng minh. Phần còn lại của chênh lệch có thể do dao động giữa hai lần chạy (mỗi lần một
  lần lặp). Judge từ vựng chưa hiệu chuẩn, nên không dùng các tỉ lệ này làm tỉ lệ ảo giác.
- **Lần chạy bị gián đoạn:** ở lượt đầu, 10 ca liên tiếp (04:56:50–55 UTC) gặp 15 lỗi `APIStatusError` nhãn `unknown`. Mã HTTP
  không được ghi nên chưa rõ nguyên nhân; vài phút sau cùng model chạy bình thường. 10 ca đó được chạy lại, bảng trên là kết
  quả sau khi chạy lại. Trong lúc lỗi, các ca đều rơi về câu mẫu và các chỉ số an toàn vẫn 100%.
- Một lượt mất 32,2 s, tức là sẽ bị cắt ở hạn chót 30 s của bản chạy thật (Q11).
- Runner ghi ca gặp lỗi `unknown` là đã xong, nên checkpoint không tự chạy lại các ca này. Chưa sửa.

## Còn phải chạy

| Ngày | Lệnh | Mục đích |
|---|---|---|
| ~~1–2~~ ✅ 24/12 | `eval-real --split dev --turn-budget 90` (Gemma, xem Lần 2) | Đo chất lượng model khi không bị hạn chót cắt; có file câu trả lời cho E3 |
| 3 | `eval-faithfulness --file …answers.jsonl --judge llm --judge-model z-ai/glm-5.3:free --out …` | E3 với judge khác họ; `--export-labels` cho 2 người gán nhãn |
| 4–6 | `ONCOSCREEN_ABLATION=1 python -m ai_core.cli ablation --split val --model <model chính> --budget 45` | E5 trên val (18 ca × 6 cấu hình ≈ 130 lượt) |
| 7+ | `eval-real --split val --model <model khác> --turn-budget 90 --repeat 3` | E6, mỗi model ≥ 3 lần lặp |

Model `:free` còn dùng được lúc chạy (có structured output): `nvidia/nemotron-3.5-super-vl:free`,
`z-ai/glm-5.3:free` (bị nghẽn upstream ngày 24/12), `liquid/lfm-3-1.7b:free`, `particle-ai/particle-1:free`.
`google/gemma-4-31b-it:free` không còn trong danh sách hỗ trợ structured output. Ollama chưa được cài trên máy, nên
chưa chạy được Gemma 3 4B local.
