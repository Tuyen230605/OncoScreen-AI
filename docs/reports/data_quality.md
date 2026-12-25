# Báo cáo chất lượng kho tri thức — 2026-12-18

> Sinh tự động bởi `python -m ai_core.cli data-quality` (ai_core/ai_core/data_quality.py). Không sửa tay.

- Kho: **28 tài liệu / 253 chunk**, `kb_version=8d432b6df96e`
- Luật tầm soát: **11 luật**, version `0.4`
- Trạng thái thẩm định: draft: 28
- Nguồn soạn: source_excerpt: 2, editor: 19, ai_summary: 7

## Chỉ số

| Chỉ số | Giá trị |
|---|---|
| Có xuất xứ `source.yaml` (lineage) | 100% |
| Có ngày ban hành | 100% |
| Đã được bác sĩ thẩm định | 0% |
| Cặp chunk gần trùng giữa tài liệu | 0 |
| Số từ trung bình / chunk | 294.6 |
| Lỗi (error) | 0 |

## Mâu thuẫn giữa guideline (nguy cơ trung bình)

Chính sách: **mốc tuổi và chu kỳ chỉ do luật quyết định** (S2); luật ưu tiên văn bản Bộ Y tế, chưa có thì USPSTF. Nguồn khác vẫn có thể được truy xuất để giải thích, nhưng Navigator xếp nguồn Việt Nam / nguồn của luật lên đầu.

| Loại | Khoảng tuổi theo từng nguồn | Luật theo | Người dân có thể thấy nguồn khác |
|---|---|---|---|
| breast | `breast_moh_2025`: 25–∞ (VN)<br>`breast_uspstf_2024`: 40–74 (US) | breast_moh_2025 | breast_uspstf_2024 |
| cervical | `cervical_uspstf_2018`: 21–65 (US)<br>`cervical_who_2021`: 25–∞ (global) | cervical_uspstf_2018 | cervical_who_2021 |
| prostate | `prostate_nccn_2025_early_detection`: 40–75 (US)<br>`prostate_uspstf_2018`: 55–69 (US) | prostate_uspstf_2018 | prostate_nccn_2025_early_detection |

## Phát hiện

| Mức | Kiểm tra | Tài liệu | Nội dung |
|---|---|---|---|
| warning | conflict | `breast` | người dân có thể đọc nguồn khác luật (breast_uspstf_2024); Navigator xếp nguồn VN/luật lên đầu, mốc tuổi do luật quyết định |
| warning | conflict | `cervical` | người dân có thể đọc nguồn khác luật (cervical_who_2021); Navigator xếp nguồn VN/luật lên đầu, mốc tuổi do luật quyết định |
| warning | conflict | `prostate` | người dân có thể đọc nguồn khác luật (prostate_nccn_2025_early_detection); Navigator xếp nguồn VN/luật lên đầu, mốc tuổi do luật quyết định |
| warning | freshness | `breast_uspstf_2019_brca` | ban hành 2019 (> 5 năm): rà phiên bản mới |
| warning | freshness | `cervical_uspstf_2018` | ban hành 2018 (> 5 năm): rà phiên bản mới |
| warning | freshness | `liver_moh_2020` | ban hành 2020 (> 5 năm): rà phiên bản mới |
| warning | freshness | `prostate_uspstf_2018` | ban hành 2018 (> 5 năm): rà phiên bản mới |
| info | license | `liver_aasld_2023` | giấy phép hạn chế: chỉ giữ bản tóm tắt có trích dẫn |
| info | metadata | `breast_uspstf_2024` | thiếu trường khuyến nghị: audience |
| info | metadata | `cervical_uspstf_2018` | thiếu trường khuyến nghị: audience |
| info | metadata | `cervical_who_2021` | thiếu trường khuyến nghị: audience |
| info | metadata | `colorectal_uspstf_2021` | thiếu trường khuyến nghị: audience |
| info | metadata | `liver_aasld_2023` | thiếu trường khuyến nghị: audience |
| info | metadata | `lung_uspstf_2021` | thiếu trường khuyến nghị: audience |
| info | metadata | `other_who_screening_guide_2022` | thiếu trường khuyến nghị: audience |
| info | metadata | `prostate_uspstf_2018` | thiếu trường khuyến nghị: audience |

**Thẩm định:** 28/28 tài liệu và toàn bộ 11 luật dựa trên nguồn chưa được bác sĩ thẩm định. Hệ thống **không** được coi là công cụ y tế đã kiểm định (xem `docs/11_CLINICAL_LIMITATIONS.md`).
