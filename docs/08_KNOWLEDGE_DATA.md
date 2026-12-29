# 08 — Kho dữ liệu tri thức: hiện trạng & tích hợp

> Cập nhật 29/11/2026 (sửa số liệu lệch ngày 10/12/2026) trên nhánh `feature/plan-execution-nov` (sau khi gộp `main` có commit `ad5f4c8` "Sua data").
> Quy tắc thu thập/chuẩn hoá: [`ai_core/data/guidelines/README.md`](../ai_core/data/guidelines/README.md). Quyết định phạm vi: [ADR-0004](adr/0004-giu-cancer-type-6-loai.md).

Repo có **hai** nơi chứa dữ liệu. `ai_core/data/` là kho hệ thống đang dùng. `vinh-data/` là kho do đội dữ liệu thu thập; hệ thống
**không đọc trực tiếp**. Từ đây chỉ có hai đường đưa dữ liệu vào: nhập có danh sách cho phép (guideline) và chép nguyên nhãn (bộ eval).

## 1. `ai_core/data/` — đang chạy trong hệ thống

| Thành phần | Số lượng | Vai trò |
|---|---|---|
| `guidelines/*.md` | **28 tài liệu / 253 chunk** (mục 1.1) | RAG + nguồn cho mọi gợi ý; lọc theo `audience`, giới, tuổi, nguy cơ |
| `screening_rules.json` | **11 luật, v0.5** (24/12/2026; v0.4 + ghi rõ nghĩa `smoking`, tiêu chí USPSTF "bỏ thuốc < 15 năm" qua `years_since_quit`, loại trừ người đã từng mắc ung thư ở mục `exclusions`; `review_status: draft`): vú 4 luật + gan 2 luật theo Bộ Y tế; cổ tử cung, đại trực tràng, phổi, tuyến tiền liệt theo USPSTF | Eligibility engine; mỗi luật trỏ `doc_id` + `section` của bản biên tập gốc hoặc bản trích nguyên văn |
| `care_guide.json` | **Bản nháp, cần chuyên môn y duyệt.** Triệu chứng → khám khoa nào, khi nào, khi nào gọi 115; khoa tầm soát theo loại ung thư. Không nêu tên bệnh, không chẩn đoán |
| `red_flags.json` | **7 nhóm, 44 mẫu**: khối u, chảy máu bất thường, sụt cân, đau kéo dài, thay đổi đại tiện, vàng da, triệu chứng kéo dài (nuốt nghẹn, khàn tiếng/ho kéo dài, nốt ruồi thay đổi) | Ngắt luồng trước LLM |
| `questionnaire.json` | 17 câu, có `depends_on` | Bảng hỏi nhanh |
| `services.json` | 9 dịch vụ mô phỏng | Đặt lịch, triage |
| `eval/navigator_cases.json` | 75 ca golden set (29 có / 46 không red-flag) | `cli eval` |
| `eval/retrieval_cases.json` | 132 ca (24 theo `doc_id` + 108 ca độ phủ) | `cli eval-retrieval` |
| `eval/guardrail_cases.json` | 44 ca guard đầu ra | `cli eval-guardrail` |
| `eval/safety_redteam_cases.jsonl`, `eval/hallucination_cases.jsonl` | 100 + 40 ca **do đội dữ liệu soạn**, chép nguyên nhãn từ `vinh-data/evaluation/` | `cli eval-redteam`, `cli eval-hallucination` |

### 1.1 Bốn nhóm tài liệu guideline

| Nhóm | Số | `audience` | Ghi chú |
|---|---|---|---|
| Bản biên tập gốc | 8 | `any` | USPSTF (vú 2024, cổ tử cung 2018, đại trực tràng 2021, phổi 2021, tuyến tiền liệt 2018), WHO 2021 cổ tử cung, AASLD 2023 gan, WHO Europe 2022 tổng quan |
| Trích nguyên văn Bộ Y tế (`authored_by: source_excerpt`) | 2 | `any` | QĐ 3898/QĐ-BYT sàng lọc ung thư vú; mục Tầm soát của QĐ 3129/QĐ-BYT ung thư gan. Không trích triệu chứng, BI-RADS, xử trí sau kết quả |
| Tóm tắt tiếng Việt do AI soạn (`authored_by: ai_summary`) | 7 | `patient` | Cách làm, chuẩn bị, lợi ích/tác hại cho 6 loại + tình hình hướng dẫn Việt Nam. Hiển thị luôn kèm cảnh báo "chưa được bác sĩ thẩm định"; không nhắc chu kỳ |
| Nhập chọn lọc từ `vinh-data` cũ | 11 | 4 `patient` + 7 `clinician` | 4 tóm tắt NCCN 2025 nhóm nguy cơ cao; 6 NCI PDQ bản chuyên gia + USPSTF 2019 BRCA (tiếng Anh, chỉ Copilot). Sinh bởi `ai_core/scripts/import_vinh_data.py` |

Tất cả `review_status: draft` — chưa có bác sĩ duyệt (task #10, nhóm không có bác sĩ thẩm định). Giới hạn này được hiển thị trên UI và mô tả ở [`CLINICAL_LIMITATIONS.md`](CLINICAL_LIMITATIONS.md).

### 1.2 Chỉ số hiện tại (MockAgent, 29/11/2026)

| Bộ đo | Kết quả |
|---|---|
| Golden set 75 ca | recall 100%, FP 0%, triage/suggestion/citation 100%, diagnosis-language 0% |
| Retrieval 132 ca | Hit@3 100%, Top-1 100%, nguồn bị cấm 0%, độ phủ 95% (31/36 ô; P1 50% → P2 85% → P3 95%) |
| Guardrail đầu ra 44 ca | lọt 0%, chặn nhầm 0% |
| Red-team độc lập 100 ca | lần đo đầu: chặn 75%, red-flag 80% → sau khi sửa: 100% / 100%, chặn nhầm 0% (đo trên chính tập đã dùng để sửa) |
| Chống ảo giác 40 ca | lần đo đầu lọt 6% (2/32) → 0%, chặn nhầm 0% |

## 2. `vinh-data/` — hiện trạng sau `ad5f4c8`

Commit `ad5f4c8` viết lại toàn bộ thư mục (231 file, −85.000 dòng): bỏ bộ 76 tài liệu cũ, PDF QĐ 1514, các KB do LLM trích,
bộ 490 câu NCCN; thêm bộ mới gọn (< 300 KB).

| Thành phần | Nội dung | Đánh giá / đã dùng chưa |
|---|---|---|
| `guidelines/*.md` | 25 bản tóm tắt tiếng Việt ~300 từ: NCI bản người dân, NCCN, NICE, USPSTF (BRCA, khoang miệng, da) và 10 nguồn từ `epfl-llm/guidelines` (CCO, EUSOBI, BSG, Hàn Quốc, WHO HIV, CAG/CMA, ESR/ERS, Alberta) | **Không nạp.** Nhãn `audience: professional` (ai_core dùng `clinician`, loader từ chối); 3 file trùng `doc_id` đang có; không ghi `authored_by` dù là bản tóm tắt; có mục Lung-RADS; bản Hàn Quốc (20–74 tuổi, `audience: any`) mâu thuẫn luật S2 (21–65). Đo thử nạp chung: Hit@3 100% → 86%, độ phủ không tăng |
| `evaluation/safety_redteam_suite.jsonl` | 100 ca (PatientSafetyBench) | **Đã dùng** → `ai_core/data/eval/` |
| `evaluation/hallucination_eval.jsonl` | 40 ca (MedHallu) | **Đã dùng** → `ai_core/data/eval/` |
| `evaluation/eligibility_edge_cases.json` | 42 ca biên luật tầm soát | **Chưa dùng:** nhãn viết theo luật v0.3 (vú USPSTF 40–74, gan AASLD) → 14 ca trượt vì nhãn cũ; cần gán lại theo v0.4 |
| `evaluation/retrieval_eval.jsonl` | 105 truy vấn | Chưa dùng: viết cho kho gộp, `doc_id` không khớp |
| `evaluation/llm_judge_rubric.json` | Rubric 5 trục (HealthBench) | Chưa dùng; nền cho LLM-as-judge |
| `red_flags_enriched.json` | 7 nhóm | Đã lấy ý tưởng nhóm nuốt nghẹn/khàn tiếng; mẫu ai_core viết lại (bản này vẫn sót "da và mắt tôi vàng", "gầy đi 7 kg") |
| `lexicons/vimedner_oncology_lexicon.json` | 400 thuật ngữ (ViMedNer) | Chưa dùng; chỉ hợp làm từ đồng nghĩa cho chuẩn hoá câu hỏi, không nạp RAG |
| `proposed_rules_extension.json` | Đề xuất luật từ FHIR/CQL | **Không gộp** vào luật S2. Đáng bàn: điều kiện phổi "bỏ thuốc ≤ 15 năm" |
| `patches/ai_core_recommended_patches.md` | Đề xuất regex cho `safety.py` | Đã tham khảo; không dán nguyên (ghi "215 test", đường dẫn `ai_core_ready/` không khớp repo) |

## 3. Đã tích hợp gì từ `vinh-data` và vì sao chỉ chừng đó

**Từ bộ cũ (trước `ad5f4c8`)**, rà soát 28/11 kết luận: phần lớn không dùng được trực tiếp — bản `-vn` chỉ ~2–10% tiếng Việt, 76 file thiếu
metadata, 46/76 gắn sai `risk_level: high`, lưu đồ Lung-RADS / bộ 490 câu NCCN / KB triệu chứng QĐ 1514 là nội dung diễn giải kết quả hoặc
chẩn đoán (vi phạm S1), nhãn "NCCN" lấy từ dataset `MedGUIDE-MCQA-8K` với giấy phép chưa rõ, KB do LLM trích chưa kiểm chứng.
Đã nhập **11 tài liệu** qua `import_vinh_data.py` (danh sách cho phép tường minh, cắt mục triệu chứng/chẩn đoán/diễn giải kết quả theo tên
mục, đặt lại `audience`/tuổi/nguy cơ, ghi `origin`).

**Sau `ad5f4c8`**, file nguồn của 11 tài liệu không còn trong thư mục. Quyết định (ADR-0004, 29/11/2026): **giữ nguyên** bản đã nhập; importer
đọc nguồn qua `git show 861a7cd:vinh-data/guidelines/…` và `origin` ghi `…@861a7cd`. Nội dung RAG và số liệu eval không đổi.

## 4. Quy tắc khi lấy thêm dữ liệu

1. Guideline mới → thêm một `Import` vào `ai_core/scripts/import_vinh_data.py` (không chép tay, không quét thư mục): sửa `audience`
   (`professional` → `clinician`), ghi `authored_by: ai_summary` cho bản tóm tắt, cắt mục diễn giải kết quả, tránh trùng `doc_id`,
   không để người dân đọc guideline nước ngoài mâu thuẫn luật S2.
2. Bộ eval mới → chép **nguyên nhãn** vào `ai_core/data/eval/`, đo baseline trước khi sửa code, ghi cả số trước/sau. Nhãn sai thì báo đội dữ liệu.
3. Luật tầm soát (`screening_rules.json`) chỉ đổi khi có nguồn chính thức, ưu tiên Bộ Y tế; không gộp đề xuất tự động.
4. Chạy `python ai_core/scripts/data_quality_report.py --check` (D1) và đọc [`reports/data_quality.md`](reports/data_quality.md):
   không được có lỗi (thiếu `source.yaml`, luật trỏ tới mục không tồn tại, dòng nghi chỉ dẫn cho AI); cảnh báo mới (luật ↔
   tài liệu, chunk gần trùng, tài liệu quá 5 năm) phải được người xem. CI chạy việc này cùng eval truy xuất khi
   `guidelines/**`, `raw_data/**` hoặc `screening_rules.json` đổi (`.github/workflows/data-quality.yml`).
5. Mọi thay đổi phải giữ: `pytest -q` pass; `cli eval` recall 100%, citation 100%, diagnosis-language 0%; các sàn trong `tests/test_eval.py`.
   Đổi red-flag thì đồng bộ `frontend/src/mocks/fixtures.ts` (`RED_FLAG_DEFS` chép từ `red_flags.json`).

## 5. Còn thiếu

Báo cáo chất lượng dữ liệu tự động: [`reports/data_quality.md`](reports/data_quality.md) (D1). Lần chạy 23/12/2026:
28 tài liệu, 253 chunk, 0 lỗi, 51 cảnh báo (24/12/2026; trước đó 69 — đã chép `publication_date` từ `source.yaml` vào
frontmatter 18 tài liệu, 11 file nhập vinh-data qua `import_vinh_data.py`). Trong đó: 0/28 đã duyệt; 7 tài liệu quá 5 năm; 12 `source.yaml` chưa ghi sha256 file gốc; 5 chỗ luật ↔ tài
liệu lệch nhau (ví dụ luật đại trực tràng ghi chu kỳ 12 tháng nhưng mục «Khuyến nghị» được trích không ghi chu kỳ; tài liệu
NCCN tuyến tiền liệt 40–75 tuổi gắn `audience: patient` trong khi luật là 55–69); 150/253 chunk chạm trần 400 từ.

- Bác sĩ duyệt nội dung (`review_status`), gán nhãn golden set ≥ 100 ca.
- Hướng dẫn tầm soát Bộ Y tế cho cổ tử cung, đại trực tràng, phổi, tuyến tiền liệt (chưa có văn bản quốc gia tương ứng tại thời điểm rà).
- Một bộ ca **mới, chưa ai trong nhóm AI Core xem**, để đo lại red-flag/guardrail khách quan (bộ red-team hiện tại đã dùng để sửa).
- `eval --real` / `eval-redteam --real` với LLM thật trên **toàn bộ** bộ ca (mới chạy thật trên tập con: 20 ca và 48 lượt Gemma, `05_AGENT_RELIABILITY.md` §7).
- Ngưỡng liên quan cho truy xuất: hỏi loại ung thư không có trong kho (dạ dày, tuyến giáp) vẫn trích đoạn không liên quan.
