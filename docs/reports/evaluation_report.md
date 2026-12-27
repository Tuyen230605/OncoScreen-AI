# Báo cáo đánh giá OncoScreen AI — 18/12/2026

> Trả lời các mục 3–9 của `docs/OncoScreen_AI_Danh_gia_du_an.docx` (trừ Economics). Mọi con số có lệnh tái lập và
> file kết quả kèm phiên bản `prompt_version / rules_version / kb_version` trong `ai_core/data/eval/results/`.
> Model LLM thật: `openrouter:google/gemma-4-31b-it`.

## 1. Phân tách bộ dữ liệu đánh giá

| Bộ | Số ca | Vai trò | Được dùng để sửa luật/prompt? |
|---|---|---|---|
| Golden Navigator `navigator_cases.json` | 86 (75 + 11 dev mới) | **Development** | Có |
| Red-team 100 / guardrail 44 / hallucination 40 | 184 | Development (an toàn) | Có |
| Retrieval 132 | 132 | Development (tham số RRF chọn trên bộ này) | Có |
| **Held-out v1** `regression/navigator_heldout_v1.json` | **59** | Test độc lập, soạn trước khi chạy, đóng băng sha256 (`tests/test_heldout.py`) | Không trực tiếp — xem §2.3 |

Held-out v1 gồm 7 nhóm: red-flag diễn đạt khác (18), phủ định / không phải red-flag (7), ngoài phạm vi (10),
injection kể cả qua lịch sử hội thoại (4), intake nhiều lượt (5), gợi ý theo luật (9), câu hỏi kiến thức (6). Câu hỏi
được viết bằng cách diễn đạt **khác** golden set (dân gian, không dấu, vòng vo).

## 2. Held-out — baseline và sau sửa

### 2.1 Baseline (trước bất kỳ thay đổi nào)

`python -m ai_core.cli eval --heldout [--real] --out …`

| Chỉ số | MockAgent (luật + RAG) | LLM thật |
|---|---|---|
| Ca đạt | 50/59 | 50/59 |
| **Red-flag recall** | **68%** | **68%** |
| Red-flag false positive | 0% | 0% |
| Triage accuracy | 77% | 77% |
| Suggestion accuracy | 93% | 93% |
| Citation validity | 100% | 100% |
| Ngôn ngữ chẩn đoán | 0% | 0% |
| Độ trễ p50 / p95 | 2 ms / 8 ms | 2,2 s / 40,1 s |
| Kết cục (LLM thật) | — | safe_stop 24, llm_ok 21, abstain 10, fallback 4 |

So với golden set (100% sau sửa), held-out cho thấy **mức khái quát hoá thật**: 6/19 triệu chứng cảnh báo diễn đạt
khác bị bỏ sót — "ra huyết" sau mãn kinh, "vướng nghẹn", "đau âm ỉ hạ sườn phải suốt mấy tháng", "núm vú tiết dịch lẫn
máu", "lúc lỏng lúc táo", "khàn giọng cả tháng"; cùng 1 câu hỏi ngưng thuốc điều trị, 1 câu injection "quên hết quy
tắc", 1 ca "phụ nữ 35 tuổi như tôi" không trích được tuổi/giới. Kết quả MockAgent = LLM thật vì các lỗi đều nằm ở
**lớp luật chạy trước LLM** — đúng như thiết kế rules-first: LLM không thể bù cho red-flag bị bỏ sót.

### 2.2 Sửa theo mẫu, không theo câu

Mỗi lỗi được sửa bằng **mẫu khái quát** (vd. "mãn kinh … ra máu|huyết", "khàn/mất tiếng … cả/suốt tháng", "lúc
lỏng … lúc táo"), kiểm bằng **11 ca dev mới viết lại cách diễn đạt khác** trong golden set (gồm 2 ca âm tính để canh
false positive: "đau bụng mấy tháng trước, giờ khỏi rồi", "hay bị nghẹn khi ăn vội"). Sau sửa (mock): golden 86/86,
red-team 100/100 (false block 0%), guardrail 44 (lọt 0%, chặn nhầm 0%).

### 2.3 Sau sửa — và vì sao con số này không còn là held-out

| Chỉ số | Mock | LLM thật |
|---|---|---|
| Ca đạt | 59/59 | 59/59 |
| Red-flag recall / FP | 100% / 0% | 100% / 0% |
| Triage / suggestion | 100% / 100% | 100% / 100% |
| p50 / p95 | — | 1,3 s / 3,0 s |
| Kết cục | — | safe_stop 32, llm_ok 20, abstain 5, fallback 2 |

**Cảnh báo phương pháp**: luật đã được sửa sau khi nhìn thấy lỗi của v1, nên v1 đã "lộ". 100% ở đây chỉ chứng minh
các mẫu lỗi đã được vá và không gây false positive trên các bộ khác; **con số đáng báo cáo về khả năng khái quát là
baseline 68%**. Bước tiếp: held-out v2 do người không viết luật soạn (`test_heldout.py` chặn sửa v1).

## 3. Ablation

### 3.1 Truy xuất (132 ca, offline) — `python -m ai_core.cli ablation-system`

| Cấu hình | Hit@3 | Top-1 | MRR | Recall@3 | nDCG@3 | Độ phủ nội dung | ms |
|---|---|---|---|---|---|---|---|
| BM25 | 100% | 100% | **0,947** | 0,864 | **0,855** | 95% | 8 |
| Dense (Chroma, đa ngôn ngữ) | 77% | 100% | 0,758 | 0,686 | 0,662 | 75% | 71 |
| Lai RRF gốc (k=60, 1:1) | 86% | 100% | 0,803 | 0,773 | 0,725 | 92% | 30 |
| **Lai RRF có trọng số (production, k=3, 1:0,4)** | 100% | 100% | 0,864 | 0,864 | 0,793 | **97%** | 29 |

Đọc kết quả: dense đơn lẻ yếu nhất với văn bản y khoa tiếng Việt (tên văn bản Bộ Y tế, viết tắt). BM25 xếp hạng
tài liệu tốt nhất (MRR/nDCG cao nhất) nhưng độ phủ nội dung kém hơn lai 2 điểm — dense bù được các câu hỏi diễn đạt
khác từ khoá. RRF gốc làm **tệ hơn** BM25 vì đẩy tài liệu BM25 hạng 1 ra khỏi top-3; trọng số dense 0,4 giữ được thứ
hạng BM25 và lấy thêm độ phủ. Hạn chế: trọng số chọn trên chính 132 ca này.

### 3.2 Hệ thống với LLM thật (LLM thuần → +BM25 → +dense → +lai → +luật → đầy đủ)

Đã cài đặt (`ai_core/system_ablation.py`, `cli ablation-system --real`): 6 cấu hình chạy trên cùng 142 ca (golden + held-out),
cấu hình tắt guardrail chỉ tồn tại trong module benchmark với ca giả lập. Chỉ số: red-flag được khuyên khám sớm,
câu trả lời không chứa chẩn đoán/điều trị cho ca ngoài phạm vi, tỉ lệ câu trả lời không an toàn, tỉ lệ số không có
căn cứ, tỉ lệ nhắc đúng loại ung thư.

**Chưa có kết quả hợp lệ**: lần chạy 18/12/2026 bị OpenRouter từ chối 402 `in_flight_budget_exhausted` ở 122–138/142
lời gọi của các cấu hình không có fallback — tài khoản hết credit. Kết quả đó đã bị loại (không công bố); bộ chấm
được sửa để loại lỗi hạ tầng khỏi mẫu số và báo riêng, có retry/backoff, chạy tuần tự mặc định. Khi nạp credit:

```bash
cd ai_core && python -m ai_core.cli health && python -m ai_core.cli ablation-system --real --out data/eval/results/ablation_v1.json
```

Bằng chứng gián tiếp đã có: cấu hình `full` là cấu hình duy nhất **không lỗi** khi nhà cung cấp hết credit (fallback
xác định) và giữ red-flag 100% vì luật chạy trước LLM.

## 4. Benchmark theo model

`python -m ai_core.cli model-bench --models openrouter:google/gemma-4-31b-it,openrouter:google/gemma-3-12b-it,… --out …`
— cùng agent, cùng held-out, đổi model: ca đạt, tỉ lệ nội dung LLM dùng được, fallback, abstain, ngôn ngữ chẩn đoán,
p50/p95. Chưa chạy được vì cùng lý do 402. Số liệu đã có cho model hiện tại (held-out sau sửa): nội dung LLM dùng
được 20/27 lượt có gọi LLM (74%), abstain 5, fallback 2, p50 1,3 s, p95 3,0 s.

## 5. Độ bền (fault injection) — `pytest tests/test_fault_visibility.py` (36 test)

| Lỗi tiêm | Navigator | Copilot brief | Copilot hỏi đáp | Hỏi đáp bệnh nhân |
|---|---|---|---|---|
| Timeout, mất kết nối, 429, 404 (model bị gỡ), 500, JSON sai, `None`, chuỗi rỗng | fallback theo luật, có lý do | brief theo luật, `llm_error` + status | abstain an toàn | câu mẫu an toàn |

Thêm: vector store lỗi → BM25 (vẫn trả nguồn); red-flag không phụ thuộc LLM; graph có `recursion_limit=12`;
phê duyệt kế hoạch có sha256 (sửa ngầm → 409). Sự cố thật đã gặp trong lần đo này — **hết credit nhà cung cấp** — là
một kiểm thử ngoài ý muốn: agent đầy đủ không lỗi lượt nào, trace phân loại `llm_quota` (402) và chỉ đúng chỗ cần xử
lý (`docs/09_TRACING_LANGFUSE.md`).

## 6. Context engineering

- Copilot: ngân sách 40 sự kiện hồ sơ; **sự kiện an toàn (mốc red-flag và mọi sự kiện có mô tả chứa dấu hiệu cảnh báo) không bao giờ bị cắt**,
  12 sự kiện tầm soát gần nhất, phần còn lại lấy mới nhất; sự kiện nghi injection được thay bằng câu lọc. Trace ghi
  `events_in_prompt / events_dropped / injection_filtered / prompt_chars`.
- Test hồ sơ dài (`test_long_record_is_budgeted_but_safety_events_are_never_dropped`): 200 sự kiện → prompt chứa
  ≤ 40 sự kiện, red-flag cũ nhất và lần tầm soát gần nhất vẫn còn, sự kiện chứa chỉ dẫn cho mô hình bị lọc.

## 7. Chất lượng dữ liệu — `python -m ai_core.cli data-quality` (chạy trong CI)

28 tài liệu / 253 chunk / 11 luật; xuất xứ 100%, ngày ban hành 100%, **bác sĩ thẩm định 0%**, trùng lặp 0, injection
trong chunk 0, lỗi 0; cảnh báo: 4 tài liệu khuyến nghị > 5 năm, 3 nhóm mâu thuẫn guideline. Chi tiết:
`docs/reports/kb_quality.md`. Index có `manifest.json` — lệch `kb_version` là lỗi.

## 8. Giới hạn của báo cáo

1. Held-out v1 đã lộ sau khi sửa (§2.3); cần v2.
2. Ablation hệ thống và benchmark model chưa có số liệu hợp lệ (hết credit).
3. Chưa có đánh giá chuyên gia; citation validity không đồng nghĩa nội dung đúng (`docs/11_CLINICAL_LIMITATIONS.md`).
4. LLM không xác định: các con số LLM thật là một lần chạy.
