# Kiến trúc tổng thể Hệ thống AI Kiểm tra Đạo văn (Chặng 1 → Chặng 4)

Tài liệu tổng hợp kiến trúc hoàn chỉnh của mô-đun kiểm tra tương đồng / đạo văn tiếng Việt trong dự án DATN sau khi hoàn tất cả 4 chặng nâng cấp.

---

## 1. Luồng xử lý End-to-End

```mermaid
flowchart TD
    Upload["Tải tệp PDF / DOCX (ClamAV + MinIO)"] --> Mode{"Ngữ cảnh gọi"}
    Mode -- "Sinh viên thử bản nháp" --> DraftJob["Job DRAFT (check_scope = INTERNAL)"]
    Mode -- "Sinh viên nộp chính thức" --> OfficialJob["Job AUTO (scope = AI_DEFAULT_OFFICIAL_SCOPE)"]
    Mode -- "Khoa kiểm tra lại / đối soát" --> RecheckJob["Job RECHECK/RECONCILE (INTERNAL | EXTERNAL | FULL)"]

    DraftJob --> Parse["Cô lập Parser + PaddleOCR (trang scan / PDF ít chữ)"]
    OfficialJob --> Parse
    RecheckJob --> Parse

    Parse --> Norm["Chuẩn hóa Unicode NFC, tách câu, lọc Mục lục / TLTK / Code / Trích dẫn"]
    Norm --> ScopeRoute{"Phạm vi kiểm tra"}

    ScopeRoute -- "INTERNAL hoặc FULL" --> Lexical["Lớp 1: Winnowing (k=5, w=4) + Smith-Waterman (Nội bộ)"]
    ScopeRoute -- "INTERNAL hoặc FULL" --> Semantic["Lớp 2: Đối chiếu Ngữ nghĩa / Paraphrase (Local TF-IDF / Embedding API)"]
    ScopeRoute -- "EXTERNAL hoặc FULL" --> External["Lớp 3: Học thuật (OpenAlex/Crossref/arXiv) + Web chống SSRF"]

    Lexical --> Union["Gộp khoảng khớp theo Interval Union + Phân tách nhóm nguồn"]
    Semantic --> Union
    External --> Union

    Union --> Explain["Lớp 4: Giải thích minh chứng AI có kiểm soát (Prompt-injection safe + Fallback)"]
    Explain --> Save["Lưu báo cáo bất biến + report_documents + external_sources/matches"]

    Save --> Viewer["Document Viewer 2 cột (Highlight theo tọa độ thật + Lọc động + Compare v1↔v2)"]
    Save --> Export["Xuất PDF / CSV kèm mã toàn vẹn SHA-256 (X-Report-SHA256)"]

    OfficialJob --> FacultyVerify{"Khoa xác minh hồ sơ"}
    FacultyVerify -- "VERIFIED" --> AutoIndex["Chỉ bài nộp được Khoa duyệt mới nạp vào ai.documents"]
    FacultyVerify -- "Không lưu bản nháp" --> NoIndex["Bản nháp tuyệt đối không nạp vào kho"]
```

---

## 2. Tổng quan 4 tầng thuật toán & An toàn dữ liệu

| Tầng | Thành phần chính | Nhiệm vụ & Giới hạn bảo mật |
|---|---|---|
| **Trích xuất & OCR** | `IsolatedParser`, `SocketOcrClient`, `merge_ocr_into_document` | Cô lập container (`network_mode: none`), tự động OCR trang PDF scan hoặc trang `mixed` ít chữ (< 40 token) và khử trùng lặp text. |
| **Từ vựng nội bộ** | `lexical.py`, `postgres_lexical.py` | Winnowing 2 kênh (có dấu & không dấu tiếng Việt) + kéo dài `EXACT` (>= 8 token) & `NEAR_EXACT` Smith-Waterman (>= 12 token). |
| **Ngữ nghĩa / Paraphrase** | `semantic.py` | `LocalVietnameseSemanticMatcher` (từ ghép 2 từ + unigram TF-IDF + chuẩn hóa từ đồng nghĩa tiếng Việt) hoặc API Embedding; chỉ tính phần `semantic_only_percent` chưa bị Lexical bao phủ. |
| **Nguồn ngoài & SSRF** | `external_sources.py` | OpenAlex, Crossref, arXiv (`defusedxml`), Brave/Gemini Grounding + `safe_fetch_url()` chặn mọi IP private/loopback/link-local/redirect độc hại; loại bỏ `SNIPPET_ONLY`. |
| **Giải thích & Toàn vẹn** | `llm_explanation.py`, `reports.py`, `exporter.py` | Chỉ tổng hợp từ tối đa 5 bằng chứng có điểm cao nhất, validate Schema chặt với Pydantic; tính SHA-256 `report_hash` trên dữ liệu bất biến. |

---

## 3. Hợp đồng API chính của mô-đun AI

| Phương thức & Đường dẫn | Vai trò được phép | Chức năng |
|---|---|---|
| `POST /api/v1/thesis/assignments/{id}/similarity-precheck` | `STUDENT` | Kiểm tra nháp (luôn chạy `INTERNAL`, quota riêng) |
| `GET /api/v1/thesis/submission-versions/{id}/similarity-report` | `STUDENT`, `ADVISOR`, `FACULTY`, `PANEL` | Xem báo cáo mới nhất (`PANEL` chỉ thấy tóm tắt đã lọc) |
| `GET /api/v1/thesis/submission-versions/{id}/compare` | `STUDENT`, `ADVISOR`, `FACULTY` | So sánh 2 phiên bản `v1 ↔ v2` cùng đồ án |
| `POST /api/v1/ai/similarity-checks/recheck` | `FACULTY` | Kiểm tra lại nhiều bài nộp với chọn `check_scope` |
| `POST /api/v1/ai/similarity-checks/reconcile-offering` | `FACULTY` | Đối soát cả đợt học phần với `check_scope` |
| `GET /api/v1/ai/similarity-reports/{id}` | `STUDENT`, `ADVISOR`, `FACULTY` | Chi tiết báo cáo kèm `source_breakdown` & `report_hash` |
| `GET /api/v1/ai/similarity-reports/{id}/matches` | `STUDENT`, `ADVISOR`, `FACULTY` | Danh sách đoạn khớp hỗ trợ lọc `type`, `source_label`, `source_category` |
| `GET /api/v1/ai/similarity-reports/{id}/document` | `STUDENT`, `ADVISOR`, `FACULTY` | Nội dung các khối văn bản theo trang cho Document Viewer 2 cột |
| `POST /api/v1/ai/similarity-reports/{id}/recalculate` | `STUDENT`, `ADVISOR`, `FACULTY` | Lọc loại trừ động & tính lại `%` tức thì theo Interval Union (read-only) |
| `GET /api/v1/ai/similarity-reports/{id}/export` | `FACULTY` | Tải CSV/PDF kèm header `X-Report-SHA256` & dòng mã toàn vẹn |

---

## 4. Các biến môi trường vận hành quan trọng

Xem mẫu cấu hình tại [.env.example](file:///c:/Users/admin/Downloads/DATN/.env.example) và [compose.yaml](file:///c:/Users/admin/Downloads/DATN/compose.yaml):
- `AI_PLAGIARISM_ENABLED`: Bật/tắt toàn bộ hệ thống kiểm tra đạo văn.
- `AI_DEFAULT_OFFICIAL_SCOPE`: Phạm vi mặc định cho bài nộp chính thức (`INTERNAL` | `EXTERNAL` | `FULL`).
- `AI_OCR_ENABLED`: Bật PaddleOCR cho trang PDF scan / ít chữ.
- `AI_SEMANTIC_ENABLED`, `AI_SEMANTIC_PROVIDER`, `AI_SEMANTIC_THRESHOLD`: Bật phát hiện diễn đạt lại (`local` | `gemini` | `openai_compatible`).
- `AI_LLM_EXPLANATION_ENABLED`, `AI_LLM_PROVIDER`, `AI_LLM_MODEL`: Sinh tóm tắt & phân loại minh chứng tiếng Việt (`auto` | `gemini` | `groq` | `openrouter`).
- `AI_EXTERNAL_ACADEMIC_ENABLED`, `AI_EXTERNAL_WEB_ENABLED`, `AI_EXTERNAL_MAX_QUERIES`, `AI_EXTERNAL_TIMEOUT_SECONDS`, `AI_EXTERNAL_MAILTO`, `BRAVE_SEARCH_API_KEY`: Cấu hình truy vấn nguồn học thuật & web.
