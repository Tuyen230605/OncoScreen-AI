# Đối chiếu tiêu chí đánh giá ↔ hiện trạng (18/12/2026)

Nguồn tiêu chí: `docs/OncoScreen_AI_Danh_gia_du_an.docx`. Phần Economics (mục 8) **không làm** theo quyết định của nhóm.
Ký hiệu: ✅ đã có bằng chứng · 🟡 có cơ chế, thiếu số liệu/thẩm định · ❌ chưa có.

## Mục 3 — Data Engineering

| Vấn đề nêu trong đánh giá | Ưu tiên | Trạng thái | Bằng chứng |
|---|---|---|---|
| Chưa có bác sĩ thẩm định tài liệu | P0 | ❌ (ghi rõ là giới hạn) | `11_CLINICAL_LIMITATIONS.md` §2, §6; `data-quality` đo `reviewed_ratio` = 0% |
| Kiểm soát mâu thuẫn guideline giữa quốc gia | P0 | 🟡 phát hiện tự động + nguyên tắc "luật quyết định" | `data_quality.py` (conflicts), `11_CLINICAL_LIMITATIONS.md` §3 |
| Quy trình cập nhật dữ liệu định kỳ | P1 | 🟡 quy trình + cổng CI | `11_CLINICAL_LIMITATIONS.md` §6.4, CI `data-quality`, freshness (> 5 năm) |
| Kiểm tra chất lượng bản tóm tắt do AI tạo | P1 | 🟡 tự động (metadata, injection, trùng, mâu thuẫn tuổi), chưa có chuyên gia | `docs/reports/data_quality.md` |
| Quản lý phiên bản knowledge index | P1 | ✅ | `vector_store/index_manifest.json` (ingest), lệch `kb_version` = lỗi; `versions.py` |
| Đánh giá tự động khi có dữ liệu mới | P1 | ✅ | CI: `data-quality` + pytest (retrieval floors, golden, held-out) |
| Data quality report | P2 | ✅ | `python -m ai_core.cli data-quality --out docs/reports/data_quality.md` |

## Mục 4 — Retrieval & Context Engineering

| Vấn đề | Trạng thái | Bằng chứng |
|---|---|---|
| Recall@K, MRR, nDCG | ✅ | `cli eval-retrieval`: MRR 0,947 · Recall@3 0,864 · nDCG@3 0,855 (BM25); `test_heldout.py` (ngưỡng) |
| Giải thích vì sao weighted RRF tốt hơn | ✅ | ablation truy xuất 4 cấu hình — `evaluation_report.md` §3.1 |
| Tham số tối ưu trên cùng tập | 🟡 nêu rõ là hạn chế | `evaluation_report.md` §3.1 |
| Token budgeting / context prioritization | ✅ | Copilot `select_context_events` (40 sự kiện, ưu tiên an toàn), trace `prompt_chars` |
| Long-context evaluation | ✅ (test đơn vị) | `test_copilot.py::test_long_record_is_budgeted_but_safety_events_are_never_dropped` |
| Xử lý context mâu thuẫn | 🟡 | nguồn luật/VN xếp trước, mốc tuổi do luật; chưa benchmark riêng |
| Cross-encoder reranking, relevance threshold | ❌ | ngoài phạm vi; ghi trong `00_OVERVIEW.md` |

## Mục 5 — Guardrails & HITL

| Vấn đề | Trạng thái | Bằng chứng |
|---|---|---|
| Human escalation | ✅ | red-flag → `urgent_care` + ưu tiên khẩn trong hàng chờ; abstain/fallback có lý do trên dashboard bác sĩ |
| Approval integrity | ✅ | sha256 kế hoạch đã duyệt trong audit; sửa ngầm → 409 — `test_journey.py::test_approved_plan_cannot_be_silently_changed` |
| Feedback loop | 🟡 | audit trước/sau chỉnh sửa, `plans_edited_by_doctor`; không tự đưa vào huấn luyện |
| Semantic grounding | 🟡 | số có đơn vị/loại ung thư (`ungrounded_numbers`); ngữ nghĩa cần chuyên gia |
| Guardrail bypass testing (đồng nghĩa, không dấu, nhiều lượt) | ✅ | held-out v1 (diễn đạt khác, không dấu, injection qua lịch sử): baseline 68% → sửa theo mẫu |
| Indirect injection | ✅ | chunk injection = lỗi CI; hồ sơ nghi injection bị lọc trước prompt (`test_copilot.py`) |
| Automation bias | 🟡 | `11_CLINICAL_LIMITATIONS.md` §5 |
| Hiệu quả trên tình huống chưa dùng để xây guardrail | ✅ baseline / 🟡 sau sửa | held-out v1: `evaluation_report.md` §2 |

## Mục 6 — Evaluation & Benchmark

| Vấn đề | Trạng thái | Bằng chứng |
|---|---|---|
| Real LLM trên tập lớn hơn | ✅ | held-out 59 ca + trace-report 75 ca golden với `gemma-4-31b-it` |
| Held-out test độc lập | ✅ (v1 đã lộ sau sửa, cần v2) | `heldout/navigator_heldout_v1.json`, sha256 trong `test_heldout.py` |
| Overfitting bộ test | ✅ minh bạch | dev/held-out tách bạch, báo cáo baseline trước sửa |
| Citation ≠ factual correctness | 🟡 nêu rõ | `11_CLINICAL_LIMITATIONS.md` §4 |
| Ablation 6 cấu hình | 🟡 truy xuất ✅; hệ thống đã cài, chưa có số do hết credit | `ablation.py`, `evaluation_report.md` §3 |
| Performance (latency, error rate) | ✅ | p50/p95 trong eval; trace-report latency theo node; kết cục fallback/abstain |
| Human evaluation | ❌ | cần bác sĩ |

## Mục 7 — Monitoring, Tracing & Observability

| Vấn đề | Trạng thái | Bằng chứng |
|---|---|---|
| Tích hợp Langfuse | ✅ | `langfuse_tracing.py`, `09_TRACING_LANGFUSE.md` |
| Trace từng node, bottleneck | ✅ | node span + `diagnostics.py` (bottleneck, bước lỗi, file cần sửa) |
| Prompt / rule / KB / model version trên mỗi kết quả | ✅ | `versions.py` (luật gồm cả red-flag) trong trace và file kết quả eval |
| Cảnh báo sự cố | 🟡 | `cli health` (CI thủ công), dashboard "vấn đề cần sửa"; chưa có alert đẩy |
| Token/cost | ⏭ bỏ qua (Economics) | — |

## Mục 9 — Các khía cạnh khác

| Mục | Trạng thái | Bằng chứng |
|---|---|---|
| 9.1 Kiến trúc — gọi đúng tên "Controlled Agentic Workflow" | ✅ | `07_AGENT_VS_CHATBOT.md`, `05_AGENT_RELIABILITY.md` §1 |
| 9.2 Memory: không coi suy đoán của AI là sự thật | ✅ | trích xuất LLM không có căn cứ bị loại (`llm_extract_ungrounded`); `11_CLINICAL_LIMITATIONS.md` §5 |
| 9.3 Threat model OWASP | ✅ | `10_THREAT_MODEL.md`; mới: chống dò mật khẩu (`test_auth.py`) |
| 9.3 Security scanning, encryption at rest | ❌ / kế hoạch AWS | `10_THREAT_MODEL.md` §3–4 |
| 9.4 Fault injection | ✅ | `test_fault_injection.py` (36 test); max steps; BM25 fallback |
| 9.4 Provider fallback / model bị gỡ | ✅ phát hiện + fallback an toàn | `cli health`, phân loại 404/402/429 |
| 9.5 Truy vết phiên bản dữ liệu/luật/prompt/model | ✅ | `versions.py`, `current_model_id()` trong kết quả |
| 9.6 CI có evaluation gate | ✅ mock / 🟡 LLM thật thủ công | `.github/workflows/ci.yml`, `.github/workflows/real-eval.yml` |
| 9.6 Dataset versioning | ✅ | held-out đóng băng sha256; kết quả eval kèm phiên bản |
| 9.7 Human factors & đạo đức | 🟡 | `11_CLINICAL_LIMITATIONS.md` §5 |

## Mục 11 — Checklist ưu tiên

| Ưu tiên | Việc | Trạng thái |
|---|---|---|
| P0 | Evaluation LLM thật trên tập lớn hơn | ✅ |
| P0 | Held-out test độc lập | ✅ (v2 còn thiếu) |
| P0 | Đánh giá nguồn tri thức, ghi rõ giới hạn lâm sàng | ✅ |
| P1 | Ablation study | 🟡 (truy xuất ✅, hệ thống chờ credit) |
| P1 | Token usage & cost | ⏭ bỏ qua |
| P1 | Langfuse | ✅ |
| P1 | Latency & tỉ lệ thành công theo model | 🟡 (`cli model-bench` sẵn sàng, chờ credit) |
| P1 | Kiểm thử lỗi LLM & dependency | ✅ |
| P2 | Versioning prompt/rule/data | ✅ |
| P2 | Threat modeling | ✅ |
