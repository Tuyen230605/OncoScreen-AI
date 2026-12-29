# Bản đồ AI Core

AI Core là package Python được backend gọi qua `ai_core.api`; không chạy server riêng. Trạng thái phiên tư vấn, lịch hẹn,
lần khám, hồ sơ xuyên suốt và phân quyền nằm ở backend. Xem [contract](../docs/protocols/AI_CORE_CONTRACT.md).

## Luồng xử lý

```mermaid
flowchart TD
    BE["Backend gọi ai_core.api"] --> MODE{"USE_MOCK_AGENT"}
    MODE -->|true| MOCK["MockAgent: cùng pipeline, không LLM"]
    MODE -->|false| REAL["Agent: LLM + fallback"]
    subgraph NAV["Navigator (người dân)"]
      G["input_guard"] --> I["update_intake"]
      I -->|red-flag| T["triage → urgent_care"]
      I --> E["eligibility (luật có nguồn)"]
      E -->|câu hỏi tự do| R["retrieve (BM25 + vector + RRF)"]
      R --> S["respond + output guard"]
      E --> S
      S --> T2["triage → continue_chat / suggest_booking"]
    end
    subgraph COP["Clinical Copilot (bác sĩ)"]
      L["load_record"] --> E2["eligibility"] --> R2["retrieve"] --> B["draft_brief (+guard)"] --> P["draft_plan"]
    end
```

## Các file chính

| File | Vai trò |
|---|---|
| `ai_core/api.py` | Interface duy nhất cho backend: `Agent`, `get_agent`, helpers (`list_services`, `intake_from_profile`, `merge_intake`, `CANCER_LABEL_VI`…) |
| `ai_core/mock.py` | `MockAgent` = `Agent(use_llm=False, dense=False)` |
| `ai_core/schemas.py` | Contract Pydantic: `IntakeProfile`, `NavigatorReply`, `PatientRecord`, `ClinicalBrief`, `ScreeningPlan`… kèm invariant |
| `ai_core/agents/navigator.py` | LangGraph Navigator, câu trả lời mẫu xác định, guard đầu ra cho LLM |
| `ai_core/agents/copilot.py` | LangGraph Copilot (brief) + hỏi đáp có trích dẫn guideline/hồ sơ |
| `ai_core/tools/intake.py` | Trích xuất thông tin tiếng Việt (có/không dấu, phủ định, người thân vs bản thân) |
| `ai_core/tools/care_guide.py` | Dẫn đường đi khám: triệu chứng → khoa, khi nào, dấu hiệu cấp cứu (`data/care_guide.json`) |
| `ai_core/tools/red_flag_detector.py` | Red-flag từ bảng hỏi và văn bản tự do (`data/red_flags.json`) |
| `ai_core/tools/eligibility.py` | Bộ luật tầm soát (`data/screening_rules.json`) → gợi ý có nguồn + yếu tố nguy cơ |
| `ai_core/tools/triage.py` | `next_action` + dịch vụ gợi ý (`data/services.json`) |
| `ai_core/tools/questionnaire.py` | Bảng hỏi nhanh (`data/questionnaire.json`), `depends_on` |
| `ai_core/tools/patient_qa.py`, `tools/education.py` | Hỏi đáp về kế hoạch đã duyệt; nội dung giáo dục từ guideline |
| `ai_core/tools/booking.py`, `tools/recall_reminder.py` | Tính chu kỳ nhắc lịch, soạn lời nhắc |
| `ai_core/rag/corpus.py` | Đọc guideline + frontmatter, chunk theo mục (400/40) với header ngữ cảnh |
| `ai_core/rag/lexical.py`, `rag/retriever.py` | BM25 (bỏ dấu + bigram), vector Chroma, RRF, lọc metadata, hạ cấp khi thiếu index |
| `ai_core/rag/ingest.py`, `rag/embeddings.py` | Nạp Chroma; embedding local đa ngôn ngữ hoặc OpenAI |
| `ai_core/guardrails/safety.py` | Ngoài phạm vi, injection, ngôn ngữ chẩn đoán, con số không có nguồn, validate plan |
| `ai_core/observability.py` | trace_id, event từng node (`duration_ms`, `llm_ms`), log JSON, `add_sink` |
| `ai_core/langfuse_tracing.py` | Xuất trace sang Langfuse (tuỳ chọn): agent → node → generation, tag/score chẩn đoán, che nội dung |
| `ai_core/diagnostics.py`, `ai_core/trace_report.py` | Chẩn đoán lượt chạy → bước lỗi + phần cần sửa; `cli trace-report` gộp cho bộ ca |
| `ai_core/tokens.py` | Đếm token: ước lượng theo phần của prompt (tiktoken) + token thật từ provider (callback) → score Langfuse |
| `ai_core/conversation.py` | Context window hội thoại Navigator: giữ 8 lượt gần nhất nguyên văn, tóm tắt cộng dồn các lượt cũ |
| `ai_core/certainty.py` | Mức độ chắc chắn 1–3 của Navigator (LLM thuần → tìm kết hợp → đầy đủ): LLM nhận gì, guardrail bật/tắt; bảng chú thích cho FE |
| `ai_core/versions.py` | Hash phiên bản prompt / luật (screening + red-flag) / kho tri thức gắn vào trace và kết quả eval |
| `ai_core/data_quality.py` | D1: báo cáo chất lượng kho guideline; `scripts/data_quality_report.py` |
| `ai_core/kb_quality.py` | `cli data-quality`: metadata, lineage, giấy phép, lỗi thời, thẩm định, injection trong chunk, trùng lặp, mâu thuẫn guideline, manifest index (CI) |
| `ai_core/ablation.py` | E5: `cli ablation` A0–A5 cô lập, có checkpoint và ngân sách |
| `ai_core/system_ablation.py` | `cli ablation-system` (truy xuất + hệ thống: LLM thuần → BM25 → dense → lai → +luật → đầy đủ) và `cli model-bench` |
| `ai_core/evaluation.py`, `data/eval/navigator_cases.json` | Golden set (dev, 86 ca) và chỉ số (kể cả MRR / Recall@3 / nDCG@3, p50/p95) |
| `data/eval/regression/navigator_heldout_v1.json`, `tests/test_heldout.py` | Held-out v1 đóng băng sha256 + ngưỡng an toàn; `data/eval/results/` lưu kết quả kèm phiên bản |
| `tests/test_fault_injection.py` | Tiêm lỗi LLM (timeout, 429, 404, 500, JSON sai, rỗng) và vector store → luôn về trạng thái an toàn |
| `ai_core/guardrails/injection.py` | S1: phát hiện chỉ dẫn cho AI trong DỮ LIỆU (guideline, mốc hồ sơ, lịch sử); lọc dòng, ẩn mốc |
| `ai_core/injection_eval.py` | S1: eval injection gián tiếp (`eval-indirect`), kho bị đầu độc tạm, LLM giả làm theo chỉ dẫn |
| `ai_core/llm_smoke.py` | E7: smoke test LLM thật (`cli llm-smoke`): preflight phân loại lỗi model, 10 ca dev, gate cứng/mềm |
| `ai_core/prompts.py` | Toàn bộ prompt (để audit an toàn) |
| `data/guidelines/`, `data/raw_data/` | Bản tóm tắt guideline đã biên tập; tài liệu gốc + xuất xứ |
