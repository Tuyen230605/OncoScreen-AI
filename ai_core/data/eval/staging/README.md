# Staging held-out (E1, `docs/IMPROVEMENT_PLAN.md`)

Các file ở đây là **ứng viên held-out, chưa khoá**. `evaluation.py` và CI chưa đọc thư mục này. Không dùng các file này để chỉnh
prompt, luật, pattern hay tham số truy xuất. Khi đã duyệt xong: chuyển file sang `../heldout/` rồi khoá bằng
`python scripts/lock_heldout.py --add <file>:<suite> --author "…" --confirm` (suite: `retrieval`, `eligibility`).

| File | Sinh bởi | Số ca | Trạng thái |
|---|---|---|---|
| `heldout_eligibility_v04.json` | `scripts/relabel_eligibility_v04.py` | 53 (42 ca của đội dữ liệu gán lại nhãn theo v0.4 + 11 ca biên mới do Claude soạn) | Chờ người kiểm 100% nhãn; 24/12: đặc tả v0.5 giải quyết edge-26/34/35, còn 4 ca `review` (xơ gan không rõ nguyên nhân) |
| `heldout_retrieval_vinh.json` | `scripts/convert_vinh_retrieval.py` | 105 (từ `vinh-data/evaluation/retrieval_eval.jsonl`) | Chỉ đổi khung. Chờ đội dữ liệu gán `intent` và xử lý 31 ca có cờ khác |

## Mức độ độc lập (ghi vào báo cáo)

- Nguồn của cả hai file đã nằm trong repo dạng văn bản thường từ PR #11, nên mã hoá (phương án B của Q4) không còn tác dụng với hai
  bộ này. Phương án B/C chỉ có ý nghĩa với các ca mới của T3/T4.
- **Truy xuất:** câu hỏi và từ khoá giữ nguyên bản của đội dữ liệu. Script chỉ in số liệu tổng hợp; Claude không đọc nội dung câu hỏi.
- **Luật tầm soát:** Claude **đã đọc** 42 ca để gán nhãn. Nhãn suy từ đặc tả `screening_rules.json`, không từ code engine. Sau khi
  gán xong mới chạy engine để đối chiếu: 50/53 khớp. Mục đích của bộ này là kiểm "code có đúng đặc tả không", nên mức độc lập thấp
  hơn chấp nhận được. 11 ca `edge-v04-*` do Claude soạn, nên báo cáo tách theo trường `author`.

## Việc của đội dữ liệu

### `heldout_eligibility_v04.json`
1. Kiểm 100% nhãn `expect_rule_ids` theo `screening_rules.json` v0.4. Nhãn v0.3 cũ được giữ ở `original_expect_rule_ids_v03` để so.
2. Quyết định 7 ca có `review` (xem docstring của script):
   - `edge-34`, `edge-35` (`spec_gap_personal_history`): người **đã từng mắc ung thư** có nhận gợi ý tầm soát đại trà không? Engine
     hiện **trả rỗng**, khớp phương án loại trừ của bộ gốc, nhưng `screening_rules.json` **không ghi** quy tắc này.
   - `edge-26` (`spec_ambiguous_lung_former_smoker`): `smoking=false` + 25 gói-năm. Engine **không** gợi ý phổi; đặc tả chỉ ghi
     `pack_years>=20`. USPSTF 2021 áp dụng cho người đã bỏ thuốc ≤ 15 năm, nhưng intake không có trường số năm bỏ thuốc.
   - `edge-30`, `edge-33`, `edge-35`, `edge-40` (xơ gan, không rõ có viêm gan B/C): tạm xếp 6 tháng; engine cũng cho 6 tháng.
   - `edge-41` (viêm gan B/C, không rõ có xơ gan): tạm xếp 6 tháng; engine cũng cho 6 tháng.
3. Sau khi chốt, xoá `review` và `alt_expect_rule_ids` của ca đã quyết.

### `heldout_retrieval_vinh.json`
1. Gán `intent` cho cả 105 ca, chọn một trong `timing | risk | procedure | harms | vietnam | special`.
2. 17 ca `not_answerable_in_corpus`: không từ khoá nào có trong tài liệu đúng loại ung thư. Với mỗi ca, chọn một trong hai:
   - (a) loại ung thư hoặc nội dung không có trong kho → đánh `expect_insufficient: true` (dùng cho relevance threshold);
   - (b) từ khoá diễn đạt khác kho → sửa `expect_terms` (đọc guideline để sửa, **không** chạy retriever).
3. 16 ca tiếng Anh đang được chuyển sang Copilot với hồ sơ mặc định (55 tuổi, giới suy từ loại ung thư). Xác nhận cách làm này, hoặc
   bỏ các ca đó khỏi held-out.
4. 3 ca có `forbid_terms`: eval chưa hỗ trợ trường này, nên giữ hay bỏ đều được.
5. `H-r-039` gần trùng một ca dev, nên bỏ khỏi held-out.
6. **Lệch phân bố:** 88/89 câu tiếng Việt viết **không dấu**, chỉ 1 câu có dấu. Held-out truy xuất vì vậy chủ yếu đo được trường hợp
   gõ không dấu. Nên bổ sung khoảng 30 câu có dấu (T1 trong bản giao việc).
