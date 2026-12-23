# Báo cáo chất lượng dữ liệu (kho guideline)

> Sinh tự động bởi `python ai_core/scripts/data_quality_report.py` (D1). Không sửa tay.
> Ngày sinh: 2026-12-24 · corpus_version=4b505d767f

**Tóm tắt:** 28 tài liệu, 253 chunk; 0 lỗi, 69 cảnh báo, 3 ghi chú.

## 1. Metadata

| Trường | Tỉ lệ tài liệu có |
|---|---:|
| `cancer_type` | 100% |
| `gender` | 100% |
| `language` | 100% |
| `risk_level` | 100% |
| `source` | 100% |
| `url` | 100% |
| `publication_date` | 36% |
| `review_status` | 100% |
| `authored_by` | 32% |
| `audience` | 71% |
| `document_type` | 100% |
| `jurisdiction` | 100% |

**Trạng thái duyệt (`review_status`):** draft: 28 — **0/28 đã được bác sĩ duyệt.**

**Người soạn (`authored_by`):** ai_summary: 7, editor: 19, source_excerpt: 2

## 2. Độ mới

Ngưỡng: quá 5 năm kể từ `publication_date` thì gắn cờ (frontmatter thiếu thì lấy ngày trong `source.yaml`).

| Tài liệu | Tuổi (năm) |
|---|---:|
| `prostate_uspstf_2018` | 8.6 ⚠ |
| `cervical_uspstf_2018` | 8.3 ⚠ |
| `breast_uspstf_2019_brca` | 7.3 ⚠ |
| `liver_moh_2020` | 6.4 ⚠ |
| `lung_uspstf_2021` | 5.8 ⚠ |
| `colorectal_uspstf_2021` | 5.6 ⚠ |
| `cervical_who_2021` | 5.5 ⚠ |
| `other_who_screening_guide_2022` | 5.0 |
| `liver_aasld_2023` | 3.6 |
| `breast_nci_2025_pdq` | 3.0 |
| `cervical_nci_2025_pdq` | 3.0 |
| `colorectal_nci_2025_pdq` | 3.0 |
| `liver_nci_2025_pdq` | 3.0 |
| `lung_nci_2025_pdq` | 3.0 |
| `prostate_nci_2025_pdq` | 3.0 |
| `breast_uspstf_2024` | 2.7 |
| `breast_nccn_2025_high_risk` | 1.6 |
| `colorectal_nccn_2025_high_risk` | 1.6 |
| `liver_nccn_2025_surveillance` | 1.6 |
| `prostate_nccn_2025_early_detection` | 1.6 |
| `breast_moh_2025` | 1.0 |
| `breast_oncoscreen_2026_procedure` | 0.1 |
| `cervical_oncoscreen_2026_procedure` | 0.1 |
| `colorectal_oncoscreen_2026_procedure` | 0.1 |
| `liver_oncoscreen_2026_procedure` | 0.1 |
| `lung_oncoscreen_2026_procedure` | 0.1 |
| `other_oncoscreen_2026_vietnam_guidance` | 0.1 |
| `prostate_oncoscreen_2026_procedure` | 0.1 |

## 3. Xuất xứ và giấy phép (`raw_data/**/source.yaml`)

| Giấy phép | Số tài liệu |
|---|---:|
| Public Domain (U.S. Government Work / NCI PDQ®) | 6 |
| U.S. Government Work — xem thông báo bản quyền của USPSTF | 6 |
| NCCN Guidelines® có bản quyền; bản tóm tắt tiếng Việt trích từ dataset nghiên cứu/giáo dục (chỉ dùng cho prototype học tập) | 4 |
| Văn bản chuyên môn công khai của Bộ Y tế Việt Nam | 2 |
| Biên soạn nội bộ dự án dựa trên tài liệu công khai của NCI, USPSTF và Bộ Y tế Việt Nam | 1 |
| Biên soạn nội bộ dự án dựa trên tài liệu công khai của CDC, NCI và WHO | 1 |
| CC BY-NC-SA 3.0 IGO (WHO) | 1 |
| Biên soạn nội bộ dự án dựa trên tài liệu công khai của NIDDK, CDC và NCI | 1 |
| Bản quyền thuộc AASLD / Wolters Kluwer — chỉ biên tập tóm tắt ngắn có trích dẫn nguồn, không phân phối lại toàn văn | 1 |
| Biên soạn nội bộ dự án dựa trên tài liệu công khai của NCI, AASLD và Bộ Y tế Việt Nam | 1 |
| Biên soạn nội bộ dự án dựa trên tài liệu công khai của CDC và NCI | 1 |
| Biên soạn nội bộ dự án dựa trên các quyết định/thông tư công khai của Bộ Y tế Việt Nam | 1 |
| CC BY-NC-SA 3.0 IGO (WHO Regional Office for Europe) | 1 |
| Biên soạn nội bộ dự án dựa trên tài liệu công khai của NCI | 1 |

## 4. Chunk

Phân bố số từ mỗi chunk (min 19, trung vị 402, max 411):

| Số từ | Số chunk |
|---|---:|
| 0–49 | 25 |
| 50–99 | 26 |
| 100–199 | 28 |
| 200–399 | 24 |
| ≥ 400 | 150 |

Chunk gần trùng giữa hai tài liệu khác nhau (Jaccard ≥ 0.8): 0.

## 5. Ma trận độ phủ

Số tài liệu theo loại ung thư × `audience`:

| Loại | patient | any | clinician |
|---|---:|---:|---:|
| breast | 3 | 1 | 2 |
| cervical | 1 | 2 | 1 |
| colorectal | 2 | 1 | 1 |
| liver | 3 | 1 | 1 |
| lung | 1 | 1 | 1 |
| other | 1 | 1 | · |
| prostate | 2 | 1 | 1 |

Số câu eval truy xuất (bộ độ phủ) theo loại ung thư × nhóm câu hỏi (`intent`):

| Loại | timing | risk | procedure | harms | vietnam | special |
|---|---:|---:|---:|---:|---:|---:|
| breast | 3 | 3 | 3 | 3 | 3 | 3 |
| cervical | 3 | 3 | 3 | 3 | 3 | 3 |
| colorectal | 3 | 3 | 3 | 3 | 3 | 3 |
| liver | 3 | 3 | 3 | 3 | 3 | 3 |
| lung | 3 | 3 | 3 | 3 | 3 | 3 |
| prostate | 3 | 3 | 3 | 3 | 3 | 3 |

## 6. Phát hiện

### Lỗi (phải sửa): 0


### Cảnh báo: 69

- **freshness** (7)
  - `breast_uspstf_2019_brca`: xuất bản 2019-08-20 (7.3 năm > 5)
  - `cervical_uspstf_2018`: xuất bản 2018-08-21 (8.3 năm > 5)
  - `cervical_who_2021`: xuất bản 2021-07-06 (5.5 năm > 5)
  - `colorectal_uspstf_2021`: xuất bản 2021-05-18 (5.6 năm > 5)
  - `liver_moh_2020`: xuất bản 2020-07-17 (6.4 năm > 5)
  - `lung_uspstf_2021`: xuất bản 2021-03-09 (5.8 năm > 5)
  - `prostate_uspstf_2018`: xuất bản 2018-05-08 (8.6 năm > 5)
- **metadata** (45)
  - `breast_nccn_2025_high_risk`: thiếu `authored_by`
  - `breast_nci_2025_pdq`: thiếu `authored_by`
  - `breast_uspstf_2019_brca`: thiếu `authored_by`
  - `breast_uspstf_2024`: thiếu `authored_by`
  - `cervical_nci_2025_pdq`: thiếu `authored_by`
  - `cervical_uspstf_2018`: thiếu `authored_by`
  - `cervical_who_2021`: thiếu `authored_by`
  - `colorectal_nccn_2025_high_risk`: thiếu `authored_by`
  - `colorectal_nci_2025_pdq`: thiếu `authored_by`
  - `colorectal_uspstf_2021`: thiếu `authored_by`
  - `liver_aasld_2023`: thiếu `authored_by`
  - `liver_nccn_2025_surveillance`: thiếu `authored_by`
  - `liver_nci_2025_pdq`: thiếu `authored_by`
  - `lung_nci_2025_pdq`: thiếu `authored_by`
  - `lung_uspstf_2021`: thiếu `authored_by`
  - `other_who_screening_guide_2022`: thiếu `authored_by`
  - `prostate_nccn_2025_early_detection`: thiếu `authored_by`
  - `prostate_nci_2025_pdq`: thiếu `authored_by`
  - `prostate_uspstf_2018`: thiếu `authored_by`
  - `breast_uspstf_2024`: thiếu `audience`
  - `cervical_uspstf_2018`: thiếu `audience`
  - `cervical_who_2021`: thiếu `audience`
  - `colorectal_uspstf_2021`: thiếu `audience`
  - `liver_aasld_2023`: thiếu `audience`
  - `lung_uspstf_2021`: thiếu `audience`
  - `other_who_screening_guide_2022`: thiếu `audience`
  - `prostate_uspstf_2018`: thiếu `audience`
  - `breast_nccn_2025_high_risk`: frontmatter thiếu `publication_date` (source.yaml ghi 2025-05-15)
  - `breast_nci_2025_pdq`: frontmatter thiếu `publication_date` (source.yaml ghi 2024-01-01)
  - `breast_oncoscreen_2026_procedure`: frontmatter thiếu `publication_date` (source.yaml ghi 2026-11-05)
  - `breast_uspstf_2019_brca`: frontmatter thiếu `publication_date` (source.yaml ghi 2019-08-20)
  - `cervical_nci_2025_pdq`: frontmatter thiếu `publication_date` (source.yaml ghi 2024-01-01)
  - `cervical_oncoscreen_2026_procedure`: frontmatter thiếu `publication_date` (source.yaml ghi 2026-11-05)
  - `colorectal_nccn_2025_high_risk`: frontmatter thiếu `publication_date` (source.yaml ghi 2025-05-15)
  - `colorectal_nci_2025_pdq`: frontmatter thiếu `publication_date` (source.yaml ghi 2024-01-01)
  - `colorectal_oncoscreen_2026_procedure`: frontmatter thiếu `publication_date` (source.yaml ghi 2026-11-05)
  - `liver_nccn_2025_surveillance`: frontmatter thiếu `publication_date` (source.yaml ghi 2025-05-15)
  - `liver_nci_2025_pdq`: frontmatter thiếu `publication_date` (source.yaml ghi 2024-01-01)
  - `liver_oncoscreen_2026_procedure`: frontmatter thiếu `publication_date` (source.yaml ghi 2026-11-05)
  - `lung_nci_2025_pdq`: frontmatter thiếu `publication_date` (source.yaml ghi 2024-01-01)
  - `lung_oncoscreen_2026_procedure`: frontmatter thiếu `publication_date` (source.yaml ghi 2026-11-05)
  - `other_oncoscreen_2026_vietnam_guidance`: frontmatter thiếu `publication_date` (source.yaml ghi 2026-11-05)
  - `prostate_nccn_2025_early_detection`: frontmatter thiếu `publication_date` (source.yaml ghi 2025-05-15)
  - `prostate_nci_2025_pdq`: frontmatter thiếu `publication_date` (source.yaml ghi 2024-01-01)
  - `prostate_oncoscreen_2026_procedure`: frontmatter thiếu `publication_date` (source.yaml ghi 2026-11-05)
- **provenance** (12)
  - `breast_moh_2025`: source.yaml chưa ghi sha256 của file gốc
  - `breast_oncoscreen_2026_procedure`: source.yaml chưa ghi sha256 của file gốc
  - `cervical_oncoscreen_2026_procedure`: source.yaml chưa ghi sha256 của file gốc
  - `cervical_who_2021`: source.yaml chưa ghi sha256 của file gốc
  - `colorectal_oncoscreen_2026_procedure`: source.yaml chưa ghi sha256 của file gốc
  - `liver_aasld_2023`: source.yaml chưa ghi sha256 của file gốc
  - `liver_moh_2020`: source.yaml chưa ghi sha256 của file gốc
  - `liver_oncoscreen_2026_procedure`: source.yaml chưa ghi sha256 của file gốc
  - `lung_oncoscreen_2026_procedure`: source.yaml chưa ghi sha256 của file gốc
  - `other_oncoscreen_2026_vietnam_guidance`: source.yaml chưa ghi sha256 của file gốc
  - `other_who_screening_guide_2022`: source.yaml chưa ghi sha256 của file gốc
  - `prostate_oncoscreen_2026_procedure`: source.yaml chưa ghi sha256 của file gốc
- **rule_vs_doc** (5)
  - `breast_moh_2025`: luật `breast_moh_over_70_sdm`: min_age=71 không có trong mục «Lịch sàng lọc ung thư vú theo hướng dẫn của Bộ Y tế Việt Nam»
  - `colorectal_uspstf_2021`: luật `colorectal_45_75`: chu kỳ 12 tháng không thấy trong mục «Khuyến nghị»
  - `breast_uspstf_2024`: khoảng tuổi tài liệu 40–74 khác luật 25–∞ (tài liệu audience=any cùng loại `breast`)
  - `cervical_who_2021`: khoảng tuổi tài liệu 25–∞ khác luật 21–65 (tài liệu audience=any cùng loại `cervical`)
  - `prostate_nccn_2025_early_detection`: khoảng tuổi tài liệu 40–75 khác luật 55–69 (tài liệu audience=patient cùng loại `prostate`)

### Ghi chú: 3

- **unused** (3)
  - `breast_nci_2025_pdq`: không được luật nào trỏ tới và không vào top-3 của truy vấn eval nào
  - `colorectal_nci_2025_pdq`: không được luật nào trỏ tới và không vào top-3 của truy vấn eval nào
  - `prostate_nci_2025_pdq`: không được luật nào trỏ tới và không vào top-3 của truy vấn eval nào
