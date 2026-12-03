# Triển khai Chặng 1 & Chặng 2 — Hybrid AI Plagiarism Detection

**Trạng thái:** Đã triển khai và kiểm thử cục bộ trên stack QA thật (`PostgreSQL 17`, `MinIO`, `ClamAV`, `Docker isolated parser`, `Edge Browser E2E`). Chưa bao gồm Internet/Academic Retrieval (Chặng 3) và Viewer 2 cột so sánh diff kiểu Turnitin (Chặng 4).

---

## 1. Tóm tắt hiện trạng & Các hạng mục đã hoàn thiện

### Chặng 1 — Sửa nợ kỹ thuật nền tảng (Commit `56f03fb`)
- **Đồng bộ baseline migration (`0001_baseline` vs HEAD `0006`+):**
  - Tách snapshot catalog gốc của `DA.sql` sang [da-baseline-manifest.json](../../backend/alembic/baseline/da-baseline-manifest.json), giữ `schema-manifest.json` cho trạng thái HEAD và cập nhật [schema_verification.py](../../backend/app/db/schema_verification.py) + [0001_baseline.py](../../backend/alembic/versions/0001_baseline.py).
  - Cập nhật [test_ai_corpus.py](../../backend/tests/test_ai_corpus.py) kiểm tra `250` index và `migration_heads()`.
- **Dọn dẹp vật lý chunk nguồn đã thu hồi (`ai.cleanup_pending`):**
  - Bổ sung `Worker.cleanup_revoked()` trong [worker.py](../../backend/app/modules/ai/worker.py) dùng `FOR UPDATE OF c SKIP LOCKED` để xóa `ai.document_chunks` của các nguồn đã `REVOKED` và xóa hàng chờ `ai.cleanup_pending` mà không ảnh hưởng tới khóa ngoại của `ai.snapshot_members` hay `ai.similarity_matches`.
- **Mở rộng PaddleOCR cho trang PDF `mixed` ít chữ:**
  - `Worker._parse()` kích hoạt OCR cho cả trang `unassessed` và trang `mixed` có dưới `40` token text layer (phòng trường hợp chèn ảnh chụp văn bản kèm số trang/header).
  - `merge_ocr_into_document()` trong [ocr.py](../../backend/app/modules/ai/ocr.py) lọc bỏ các dòng trùng với text layer sẵn có trên trang `mixed`.

### Chặng 2 — Nâng cấp Hybrid AI (Semantic Paraphrase + LLM Evidence Analysis)
- **Migration an toàn:** [0007_ai_hybrid_analysis.py](../../backend/alembic/versions/0007_ai_hybrid_analysis.py) thêm cột nullable `explanation_payload jsonb` trên `ai.similarity_reports`.
- **Tầng Semantic tiếng Việt ([semantic.py](../../backend/app/modules/ai/semantic.py) & [postgres_lexical.py](../../backend/app/modules/ai/postgres_lexical.py)):**
  - `load_semantic_chunks()` nạp có giới hạn tối đa `400` chunk thuộc `snapshot_id` (timeout 3 giây) để tìm paraphrase ngay cả khi 2 văn bản không trùng bất kỳ Winnowing 5-gram nào.
  - Hỗ trợ 2 chế độ provider:
    1. `local` (`LocalVietnameseSemanticMatcher`): không cần GPU, không cần gọi API ngoài, ánh xạ đồng nghĩa học thuật tiếng Việt (`_CONCEPT_GROUPS`) + lọc stopword (`VI_STOPWORDS`) + kết hợp cosine Concept-IDF (`0.85`) và Char 4-gram IDF (`0.15`), ngưỡng mặc định hiệu chỉnh `0.50`, tối thiểu `5` concept chung (`MIN_SHARED_CONCEPTS=5`).
    2. `gemini` (`GeminiEmbeddingProvider`, `gemini-embedding-001`) / `openai_compatible` (`OpenAICompatibleEmbeddingProvider`): dùng khi cấu hình API key, có cache theo `(provider, model, sha256(text))` và tự động fallback về `local` (`SEMANTIC_PROVIDER_FALLBACK`) nếu lỗi mạng/quota.
  - **Công thức tính tỷ lệ không đếm trùng:** chỉ xét các khoảng token hợp lệ chưa bị `EXACT` / `NEAR_EXACT` bao phủ (`semantic_only_tokens <= eligible_tokens - matched_tokens`), ghi riêng vào `semantic_only_percent`, tuyệt đối không cộng gộp hay làm sai lệch `lexical_percent`.
- **Phân tích minh chứng bằng LLM có cấu trúc ([llm_explanation.py](../../backend/app/modules/ai/llm_explanation.py)):**
  - Hỗ trợ `auto` (`gemini` → `groq` → `openrouter` theo key cấu hình trong môi trường) hoặc chọn cụ thể, dùng `httpx` timeout `15s`.
  - **Chống Prompt Injection & bịa dữ liệu:**
    - Chỉ gửi tối đa 5 cặp minh chứng trích đoạn (<= 400 ký tự), bọc trong thẻ `<untrusted_target_text>` / `<untrusted_source_text>`, loại bỏ ký tự điều khiển và thẻ đóng giả.
    - Xác thực chặt bằng Pydantic (`LlmEvidenceReport`), từ chối mọi `evidence_index` không tồn tại, luôn ép `requires_human_review = True`, không cho phép LLM sửa `%` hay kết luận đạo văn.
    - Fallback tự động sang tóm tắt xác định (`TEMPLATE`) khi thiếu key, timeout hoặc JSON sai (`explanation_status = "FALLBACK"`), không bao giờ làm hỏng job kiểm tra.
- **Hiển thị API & Frontend ([reports.py](../../backend/app/modules/ai/reports.py), [schemas.py](../../backend/app/modules/ai/schemas.py), [api.ts](../../frontend/src/features/similarity/api.ts), [ReportPanel.tsx](../../frontend/src/features/similarity/ReportPanel.tsx)):**
  - Bổ sung `semantic_only_percent`, `semantic_only_tokens`, `explanation_source`, `explanation_provider`, và per-match `ai_classification`, `ai_confidence`, `ai_explanation` (giữ nguyên ẩn danh nguồn `Nguon-<16hex>` và redaction khi nguồn bị thu hồi).

---

## 2. Kết quả kiểm thử & Benchmark đo thực tế

### Kết quả kiểm thử (đo sau chỉnh sửa cuối cùng)
- **Ruff lint:** `All checks passed!` (exit 0).
- **Backend + QA Integration (`tests/test_foundation.py` + toàn bộ 8 file `tests/test_ai_*.py`):** **89/89 PASS** (`73.70s` với PostgreSQL 17, MinIO, ClamAV 28199, Docker parser `datn-ai-parser:phase2`).
  - `test_foundation.py`: 12/12 PASS (bao gồm `test_adopt_existing_schema_preserves_records`).
  - `test_ai_parser.py`: 25/25 PASS.
  - `test_ai_lexical.py`: 11/11 PASS.
  - `test_ai_verify_and_fixes.py`: 7/7 PASS.
  - `test_ai_hybrid.py`: 5/5 PASS.
  - `test_ai_parser_qa.py`: 2/2 PASS.
  - `test_ai_corpus.py`: 6/6 PASS.
  - `test_ai_worker.py`: 6/6 PASS.
  - `test_ai_api.py`: 15/15 PASS (bao gồm `test_only_verified_final_submission_enters_corpus_and_recheck_in_dev_mode` và `test_hybrid_semantic_paraphrase_and_llm_report_end_to_end`).
- **Browser E2E (`tests/test_ai_ui.py` trên Microsoft Edge):** **1/1 PASS** (`45.66s`, toàn bộ 11 kịch bản E2E qua cả 8 vai trò).
- **Frontend (`frontend/`):** `tsc --noEmit` (PASS), `tsx --test` (**8/8 PASS**), `vite build` (PASS, 1,28s).

### Kết quả Benchmark (`backend/scripts/evaluate_plagiarism.py`)

#### A. Bộ `held-out` chuẩn Lexical (`400` nhóm nguồn `vi-synthetic-groups-v1`)
- **Exact recall:** `100%` (`3.153 / 3.153`, FN `0`) — **PASS**
- **Near-exact F1:** `99,896%` (TP `4.340`, FP `9`, FN `0`) — **PASS**
- **Same-topic FPR:** `0,0%` (`0 / 100`) — **PASS**
- **Unrelated FPR:** `0,0%` (`0 / 100`) — **PASS**
- **Retrieval @1/@5/@20 & Attribution:** `200 / 200`

#### B. Bộ so sánh `paraphrase` (`16` mẫu học thuật tiếng Việt: `3 exact`, `3 near`, `6 paraphrase`, `4 same_topic_negative`)

| Chỉ số | Baseline Lexical (`lexical-v1`) | Hybrid (`lexical-v1+semantic-vi-v1`, local) |
| :--- | ---: | ---: |
| **Precision** | `100%` | `100%` |
| **Recall tổng thể** | `50,0%` | **`75,0%`** |
| **F1 tổng thể** | `66,67%` | **`85,71%`** |
| **Paraphrase Recall (0% 5-gram trùng)** | `0,0%` (`0/6`) | **`50,0%` (`3/6`)** |
| **Same-Topic Negative FPR** | `0,0%` (`0/4`) | **`0,0%` (`0/4`)** |
| **Thời gian chạy toàn bộ 16 mẫu (CPU)** | `8,70 ms` | `30,35 ms` |

> **Giới hạn đã ghi nhận trung thực:** Bộ `local-concept-idf` nhẹ không cần GPU hay API đạt `50%` recall trên câu paraphrase thuần túy (0% từ đồng âm/n-gram) với `0%` báo nhầm cùng chủ đề. Để nâng tỷ lệ bắt paraphrase sâu hơn nữa mà vẫn giữ FPR thấp, có thể bật `AI_SEMANTIC_PROVIDER=gemini` (embedding ngữ nghĩa neural) trong `.env` và hiệu chỉnh thêm trên tập dữ liệu thực của trường.

---

## 3. Phạm vi còn lại cho các chặng sau

1. **Chặng 3 (Chưa triển khai):** Truy xuất nguồn Internet (Brave Search / Web Grounding + HTTPX/Trafilatura chống SSRF) và nguồn học thuật (OpenAlex, Crossref, arXiv) + quản lý 3 chế độ `INTERNAL_QUICK` / `STANDARD` / `DEEP_AI`.
2. **Chặng 4 (Chưa triển khai):** Document Viewer 2 cột kiểu Turnitin (PDF.js + diff từ từng đoạn) và so sánh trực quan giữa `v1` vs `v2`.
