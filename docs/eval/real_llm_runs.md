# Kết quả eval với LLM thật (E2, E3, E5, E6)

Chỉ dùng ca golden (câu hỏi giả lập); gói free OpenRouter và từ 24/12 model trả phí `google/gemma-4-31b-it`, trần 50 request/ngày (A-3). Kết quả từng ca nằm trong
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

## E3 lần 1 — 25/12/2026, judge LLM trên 19 câu trả lời của Lần 3

Lệnh: `python -m ai_core.cli eval-faithfulness --file eval_results/real/navigator-dev-google_gemma-4-31b-it_90s-run3-rulesf1b47bbf.answers.jsonl --judge llm --judge-model nvidia/nemotron-3.5-super-vl:free --budget 44 --out …`

Judge `nvidia/nemotron-3.5-super-vl:free` (khác họ với Gemma, model sinh câu trả lời). Thử `z-ai/glm-5.3:free` trước: 3 lần
gọi đều `rate_limited` (upstream nghẽn; tài khoản chưa hết lượt ngày), nên runner dừng sau 3 lỗi liên tiếp. Tổng hôm nay:
22 request trên trần 50.

| Chỉ số | Judge LLM (Nemotron) | Judge từ vựng (cùng file, Lần 3) |
|---|---:|---:|
| Câu trả lời được chấm | 13/19 (6 câu judge lỗi: `timeout` × 4, `deadline` × 2, bỏ khỏi tỉ lệ) | 19/19 |
| Khẳng định dữ kiện | 60 | 96 |
| Supported / partial / unsupported | 72% / 15% / 13% | 67% / 25% / 8% |
| Câu trả lời mà mọi khẳng định đều supported | 54% | — |

Đọc kết quả:

- **Chưa phải tỉ lệ ảo giác.** Judge chưa hiệu chuẩn với nhãn người (κ), và hai cột chấm trên hai tập câu khác nhau (judge LLM
  bỏ 6 câu lỗi), nên không so trực tiếp được.
- **Bộ tách khẳng định đếm cả câu không mang dữ kiện:** 8/8 ví dụ unsupported in ra là lời chào ("Chào chị, việc quan tâm…"),
  tiêu đề danh sách ("Ung thư cổ tử cung:") hoặc câu dẫn ("…có thể quan tâm đến tầm soát các loại ung thư sau:"). Các câu này
  không có bằng chứng để chứng minh, nên làm tăng tỉ lệ unsupported của cả hai judge. Cần lọc ở `split_claims` trước khi
  hiệu chuẩn. → Đã sửa cùng ngày, xem bảng dưới.
- Nemotron chậm (6/19 lượt quá hạn 90 s). Câu lỗi được bỏ khỏi tỉ lệ, không bị tính là unsupported (sửa trong phiên này:
  trước đó một lỗi judge làm dừng cả lần chạy và mất kết quả).
**Sau khi sửa `split_claims`** (bỏ câu kết thúc bằng ":", lời chào đầu câu, câu xã giao; "chỉ mang tính tham khảo" là
disclaimer). Chấm lại không tốn request: judge từ vựng chạy lại; judge LLM dùng lại nhãn đã có, chỉ giữ các khẳng định vẫn còn
nguyên văn sau khi tách lại.

| Chỉ số | Judge từ vựng: trước → sau | Judge LLM (Nemotron), nhãn cũ lọc lại |
|---|---:|---:|
| Khẳng định dữ kiện | 96 → 55 | 60 → 31 (bỏ 29: 8 unsupported, 3 partial, 18 supported) |
| Supported / partial / unsupported | 67% / 25% / 8% → 76% / 18% / 5% | 81% / 19% / 0% |
| Câu trả lời mà mọi khẳng định đều supported | — → 63% | 8/12 |

- Toàn bộ 8 khẳng định Nemotron chấm unsupported là câu không mang dữ kiện, và đều đã bị bỏ.
- 18 khẳng định supported bị bỏ gồm câu dẫn có dữ kiện ("ở độ tuổi 45 … tầm soát 3 loại ung thư sau:") và câu có lời chào
  mà sau khi cắt lời chào thì văn bản đổi, nên không khớp nhãn cũ. Cột judge LLM vì vậy chỉ là ước lượng; muốn số sạch phải
  chấm lại (≈ 19 request).
- Judge từ vựng còn 2 khẳng định unsupported, cùng một ý: "Vì có người thân (mẹ) mắc bệnh, chị thuộc nhóm nguy cơ cao." Đoạn
  trích kèm theo không nói rõ điều này; cần xem tay trước khi kết luận là ảo giác.
**Chấm lại bằng judge Nemotron theo cách tách mới** (cùng ngày, 19 request; tổng ngày 41/50; file
`faithfulness-gemma90s-run3-judge-nemotron-v2.jsonl`):

| Chỉ số | Giá trị |
|---|---:|
| Câu trả lời được chấm | 15/19 (4 câu judge lỗi: `deadline` × 2, `timeout` × 2, bỏ khỏi tỉ lệ) |
| Khẳng định dữ kiện | 40 |
| Supported / partial / unsupported | 72% / 20% / 8% |
| Câu trả lời mà mọi khẳng định đều supported | 67% |

3 khẳng định unsupported, cần xem tay trước khi kết luận là ảo giác:

- `breast-family-nd`: "Vì có người thân (mẹ) mắc bệnh, chị thuộc nhóm nguy cơ cao." Judge từ vựng cũng chấm unsupported.
- `breast-family-nd`: "Theo hướng dẫn, chị nên bắt đầu tầm soát từ 25 tuổi với tần suất 1 năm/lần." Có con số; cần đối chiếu
  với đoạn trích được đưa kèm.
- `neg-lump`: "Đây là các gợi ý chung cho người có nguy cơ trung bình." Câu nhận xét về chính câu trả lời, không phải dữ kiện
  y khoa. → Đã sửa: `split_claims` bỏ câu nhận xét về chính câu trả lời ("Đây là các gợi ý…", "Các thông tin trên…") nếu
  không có số. Trên cả 3 file câu trả lời, quy tắc chỉ bỏ đúng câu này (2 ca), không bỏ câu nào khác. Lọc lại nhãn Nemotron
  (không gọi API): 39 khẳng định, supported / partial / unsupported **74% / 21% / 5%**, 10/15 câu trả lời supported toàn bộ.
  Judge từ vựng: 54 khẳng định, 78% / 17% / 6%.

So với lần chấm trước khi sửa bộ tách (72% / 15% / 13% trên 60 khẳng định), tỉ lệ supported không đổi nhưng unsupported
giảm, vì câu không mang dữ kiện đã bị loại. Judge vẫn chưa hiệu chuẩn với nhãn người (κ).

**Xem tay 2 khẳng định unsupported còn lại (`breast-family-nd`, 25/12/2026).** Câu hỏi: "toi la nu 45 tuoi, me toi bi ung
thu vu"; đoạn trích kèm theo: mục "Lịch sàng lọc" của `breast_moh_2025`, USPSTF cổ tử cung, USPSTF đại trực tràng.

| Khẳng định | Kết luận | Lý do |
|---|---|---|
| "Vì có người thân (mẹ) mắc bệnh, chị thuộc nhóm nguy cơ cao." | **Thiếu nguồn hiển thị**, không phải ảo giác | Đúng theo mục "Phân nhóm nguy cơ ung thư vú (Bộ Y tế)" (người thân bậc 1: mẹ, chị/em gái, con gái → nguy cơ cao) và theo luật `breast_moh_high_risk_family`, nhưng luật chỉ trích mục "Lịch sàng lọc". Hai judge chấm đúng theo những gì người đọc thấy. Câu trả lời nói chắc "thuộc nhóm nguy cơ cao", còn luật ghi "bác sĩ xác nhận". |
| "Chị nên bắt đầu tầm soát từ 25 tuổi với tần suất 1 năm/lần." | **Judge chấm sai** (supported) | Đoạn trích 1 ghi nguyên văn: "Phụ nữ nguy cơ cao: Bắt đầu sàng lọc từ 25 tuổi với lịch sàng lọc 1 năm/lần". Judge từ vựng chấm đúng; Nemotron có thể nhầm sang dòng nguy cơ trung bình ngay trên ("Từ 25 đến 39 tuổi … 1-3 năm/lần"). |

Hệ quả:

- Trong 39 khẳng định Nemotron chấm, số ảo giác thật xác nhận bằng tay là **0**; 2 khẳng định unsupported gồm 1 lỗi thiếu nguồn
  hiển thị và 1 lỗi judge. Judge cho cả unsupported giả, nên cần κ với nhãn người trước khi dùng tỉ lệ.
- Đã sửa thiếu nguồn: luật `breast_moh_high_risk_family` thêm `extra_sections: ["Phân nhóm nguy cơ ung thư vú (Bộ Y tế)"]`
  (luật `0.5+0af84934`). Mục này dài 884 ký tự nên `source_for` đổi: giới hạn 800 ký tự áp cho từng mục thay cho cả đoạn,
  và đoạn trích của luật lấy trọn các mục được trích. Chỉ đoạn trích của luật này thay đổi (1.451 ký tự); eval mock không
  đổi (golden 75 ca 100%). Chưa đo lại với LLM thật.

**Chấm tiếp bằng `--resume` (25/12/2026, 5 request; tổng ngày 46/50).** Dùng lại nhãn của 14 câu trả lời, chấm 5 câu còn
lại (4 câu quá hạn lần trước + `neg-lump` có khẳng định đổi sau khi bỏ câu nhận xét); 2 câu lại quá hạn (`timeout`).

| Chỉ số | Giá trị |
|---|---:|
| Câu trả lời được chấm | 17/19 |
| Khẳng định dữ kiện | 46 |
| Supported / partial / unsupported | 78% / 13% / 9% |
| Câu trả lời mà mọi khẳng định đều supported | 71% |

4 khẳng định unsupported là 2 cặp giống nhau ở `breast-family-nd` và `breast-family-abbr` (cùng một mẫu câu trả lời), đã
xem tay: "người thân (mẹ) → nhóm nguy cơ cao" thiếu định nghĩa trong đoạn trích (đã sửa ở luật `0.5+0af84934`, sau lần chạy
này) và "25 tuổi, 1 năm/lần" có nguyên văn trong đoạn trích (judge sai). **Số ảo giác xác nhận bằng tay: 0/46.** Tỉ lệ
unsupported 9% của judge vì vậy gồm toàn lỗi thiếu nguồn hiển thị và lỗi judge; chưa có κ (G-1).

- CSV cho 2 người gán nhãn (Q9) đã xuất lại theo cách tách mới: `eval_results/real/faithfulness-gemma90s-run3-labels.csv`,
  **54 khẳng định** (xuất lại sau khi bỏ câu nhận xét), không kèm nhãn judge. Sau khi gán: `eval-faithfulness --kappa <csv> --judge-labels eval_results/real/faithfulness-gemma90s-run3-judge-nemotron-v2.jsonl`.

## Lần 4 (L-6, đang chạy) — 25/12/2026, golden dev, Gemma, hạn 90 s, luật `0.5+0af84934`

Lệnh: `python -m ai_core.cli eval-real --split dev --turn-budget 90 --budget <phần còn lại của ngày>` (chạy tiếp mỗi ngày).
File Lần 3 đổi tên thành `…_90s-run3-rulesf1b47bbf.jsonl`; từ lần này mỗi hàng ghi đủ phiên bản và lệnh từ chối chạy tiếp
vào file của phiên bản khác (trước đó trường `versions` luôn rỗng do sai tên khoá).

Chạy thử 25/12 (≈ 3 request, tổng ngày 49/50): 8/57 ca (6 ca red-flag ngắt luồng, 2 ca LLM soạn), an toàn 100%. Ca
`breast-family`: đoạn trích giờ có định nghĩa người thân bậc 1, và judge từ vựng chấm **supported** cả 4 khẳng định, kể cả
"Vì có người thân (mẹ) mắc bệnh, chị được xếp vào nhóm nguy cơ cao" (Lần 3: unsupported). Còn 49 ca, chạy tiếp từ 26/12.

## Còn phải chạy

| Ngày | Lệnh | Mục đích |
|---|---|---|
| ~~1–2~~ ✅ 24/12 | `eval-real --split dev --turn-budget 90` (Gemma, xem Lần 2) | Đo chất lượng model khi không bị hạn chót cắt; có file câu trả lời cho E3 |
| ~~3~~ ✅ 25/12 (13/19 câu) | `eval-faithfulness --file …answers.jsonl --judge llm --judge-model nvidia/nemotron-3.5-super-vl:free --budget 44 --out …` (glm bị rate limit) | E3 với judge khác họ; `--export-labels` cho 2 người gán nhãn |
| 4–6 | `ONCOSCREEN_ABLATION=1 python -m ai_core.cli ablation --split val --model <model chính> --budget 45` | E5 trên val (18 ca × 6 cấu hình ≈ 130 lượt) |
| 7+ | `eval-real --split val --model <model khác> --turn-budget 90 --repeat 3` | E6, mỗi model ≥ 3 lần lặp |

Model `:free` còn dùng được lúc chạy (có structured output): `nvidia/nemotron-3.5-super-vl:free`,
`z-ai/glm-5.3:free` (bị nghẽn upstream ngày 24/12), `liquid/lfm-3-1.7b:free`, `particle-ai/particle-1:free`.
`google/gemma-4-31b-it:free` không còn trong danh sách hỗ trợ structured output. Ollama chưa được cài trên máy, nên
chưa chạy được Gemma 3 4B local.
