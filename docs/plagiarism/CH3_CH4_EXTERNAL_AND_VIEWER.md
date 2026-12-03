# Triển khai Chặng 3 & Chặng 4 — Nguồn ngoài (Học thuật/Internet) và Document Viewer 2 cột

Tài liệu này mô tả chi tiết phần triển khai **Chặng 3** và **Chặng 4** trên hệ thống AI kiểm tra đạo văn của DATN, tiếp nối nền tảng Chặng 1 & Chặng 2 trong [CH1_CH2_HYBRID_IMPLEMENTATION.md](file:///c:/Users/admin/Downloads/DATN/docs/plagiarism/CH1_CH2_HYBRID_IMPLEMENTATION.md).

---

## 1. Chặng 3: Nguồn học thuật, nguồn Internet chống SSRF và 3 phạm vi kiểm tra

### 1.1 Cơ sở dữ liệu (Migration `0008_ai_external_and_viewer.py`)
- Tập tin: [0008_ai_external_and_viewer.py](file:///c:/Users/admin/Downloads/DATN/backend/alembic/versions/0008_ai_external_and_viewer.py)
- Bổ sung vào `ai.jobs` và `ai.similarity_reports`:
  - `check_scope`: `'INTERNAL' | 'EXTERNAL' | 'FULL'` (mặc định `'INTERNAL'`).
  - `source_breakdown` (`jsonb`): lưu chi tiết số token và tỷ lệ tách biệt của từng nhóm nguồn (`internal_percent`, `academic_percent`, `internet_percent`, `external_percent`, `overall_percent`).
- Tạo 3 bảng bất biến mới trong schema `ai` (gắn trigger `BEFORE UPDATE ... EXECUTE FUNCTION ai.reject_update()`):
  1. `ai.external_sources`: lưu metadata ứng viên nguồn ngoài (`source_category`, `provider`, `title`, `authors`, `published_year`, `doi`, `url`, `canonical_url`, `domain`, `verification_status`, `query_text`, `excerpt`).
  2. `ai.external_matches`: lưu các đoạn khớp được xác minh từ `FULL_TEXT_VERIFIED` hoặc `ABSTRACT_VERIFIED` (`target_span`, `source_span`, `positions`, `matched_tokens`, `source_excerpt`).
  3. `ai.report_documents`: lưu snapshot danh sách khối văn bản (`blocks`), số trang (`page`), loại khối (`kind`) và vùng loại trừ (`exclusions`) phục vụ hiển thị 2 cột không cần re-parse tệp gốc.

### 1.2 Bộ máy truy xuất nguồn ngoài & Phòng thủ SSRF (`external_sources.py`)
- Tập tin: [external_sources.py](file:///c:/Users/admin/Downloads/DATN/backend/app/modules/ai/external_sources.py)
- **Nguồn học thuật**:
  - `search_openalex()`: truy vấn `api.openalex.org/works`, tái tạo đầy đủ văn bản từ `abstract_inverted_index`.
  - `search_crossref()`: truy vấn `api.crossref.org/works`, làm sạch các thẻ JATS XML.
  - `search_arxiv()`: truy vấn `export.arxiv.org/api/query`, parse XML an toàn bằng `defusedxml.ElementTree`.
- **Nguồn Internet**:
  - `search_brave()`: qua `api.search.brave.com/res/v1/web/search` khi có `BRAVE_SEARCH_API_KEY`.
  - `search_gemini_grounding()`: fallback qua Gemini Google Search Grounding (`tools: [{"google_search": {}}]`) khi có `GEMINI_API_KEY`.
  - Làm sạch HTML bằng `html.parser.HTMLParser` (`extract_clean_html`), loại bỏ `<script>`, `<style>`, `<nav>`, `<footer>`, `<aside>`, `<noscript>`.
- **Phòng thủ SSRF (`validate_public_url`, `safe_fetch_url`)**:
  - Chỉ cho phép `http://` và `https://`, từ chối thông tin đăng nhập nhúng (`user:pass@`).
  - Chặn hostname nội bộ (`localhost`, `metadata.google.internal`, hậu tố `.local`, `.internal`, `.localhost`, `.arpa`, `.lan`, `.home`).
  - Phân giải DNS và kiểm tra mọi IP trả về bằng `ipaddress`: chặn `is_private`, `is_loopback`, `is_link_local`, `is_multicast`, `is_reserved`, `is_unspecified`.
  - Tắt tự động redirect (`follow_redirects=False`), tự theo dõi tối đa `MAX_REDIRECTS = 3` và xác thực SSRF lại từng hop redirect, giới hạn MIME text/HTML và dung lượng tối đa 2 MB.
- **Chính xác hóa minh chứng**:
  - Ứng viên tìm kiếm web ban đầu chỉ ở trạng thái `SNIPPET_ONLY`. Chỉ sau khi `safe_fetch_url()` tải và trích xuất đạt tối thiểu 120 ký tự mới nâng lên `FULL_TEXT_VERIFIED`.
  - Hàm `align_external_sources()` **tuyệt đối loại bỏ** `SNIPPET_ONLY` và `UNREACHABLE`, chỉ đối chiếu các nguồn `FULL_TEXT_VERIFIED` và `ABSTRACT_VERIFIED`.
  - Hàm `compute_source_breakdown()` gộp khoảng khớp bằng **Interval Union** (`merge_intervals`), đảm bảo token trùng đồng thời giữa Nội bộ + Học thuật + Internet không bị cộng dồn vượt quá 100%.

### 1.3 Nghiệp vụ 3 phạm vi & Bảo mật nội bộ
- **Bản nháp sinh viên (`precheck`)**: luôn chạy phạm vi `INTERNAL` (`ai.jobs.check_scope = 'INTERNAL'`).
- **Nộp chính thức (`AUTO`)**: lấy theo cấu hình `AI_DEFAULT_OFFICIAL_SCOPE` (mặc định `'INTERNAL'`, Khoa/đợt có thể cấu hình `'FULL'` hoặc `'EXTERNAL'`).
- **Khoa kiểm tra lại / đối soát (`recheck` / `reconcile`)**: UI Khoa ([FacultySimilarityPage.tsx](file:///c:/Users/admin/Downloads/DATN/frontend/src/pages/faculty/FacultySimilarityPage.tsx)) cho phép chọn trực tiếp `INTERNAL` | `EXTERNAL` | `FULL`.
- **Bảo mật nguồn nội bộ**: Trường `public_source_excerpt` trong `MatchView` luôn là `None` cho mọi kết quả `'INTERNAL'`; nguồn sinh viên nội bộ vẫn được ẩn danh hóa hoàn toàn thành `Nguon-<16hex>`. Nguồn học thuật/Internet công khai hiển thị tiêu đề, tên miền, link URL/DOI và trích dẫn công khai.

---

## 2. Chặng 4: Document Viewer 2 cột, Lọc động, So sánh phiên bản & Xuất PDF có Hash

### 2.1 Document Viewer 2 cột kiểu Turnitin (`TurnitinViewer.tsx`)
- Tập tin: [TurnitinViewer.tsx](file:///c:/Users/admin/Downloads/DATN/frontend/src/features/similarity/TurnitinViewer.tsx) & [ReportPanel.tsx](file:///c:/Users/admin/Downloads/DATN/frontend/src/features/similarity/ReportPanel.tsx).
- Người dùng chuyển đổi mượt mà giữa tab `"Tổng quan"` (bảo toàn 100% bố cục gọn cho mobile 390px và kiểm thử E2E) và `"Xem 2 cột (Turnitin)"`.
- **Cột trái**: đọc danh sách khối văn bản theo trang từ `GET /api/v1/ai/similarity-reports/{report_id}/document`, tô màu `<mark>` đúng từng đoạn khớp (`EXACT` hồng đỏ, `NEAR_EXACT` vàng hổ phách, `SEMANTIC` tím) theo tọa độ ký tự Unicode `target_locations`. Click vào `<mark>` sẽ chọn và cuộn tới thẻ nguồn tương ứng ở cột phải.
- **Cột phải**:
  - **Thanh lọc loại trừ tức thì**: bật/tắt nhóm nguồn (`Nội bộ`, `Học thuật`, `Internet`), loại trùng khớp (`EXACT`, `NEAR_EXACT`, `SEMANTIC`), ngưỡng số từ khớp tối thiểu (`≥ 1`, `8`, `12`, `20`), hoặc nhấn `Loại nguồn` trên từng nguồn cụ thể.
  - Gọi `POST /api/v1/ai/similarity-reports/{report_id}/recalculate` (tính lại **read-only** theo Interval Union trên server, **không làm thay đổi dữ liệu bất biến trong DB**) và cập nhật `%` tức thì.
  - Thẻ nguồn ngoài hiển thị liên kết URL/DOI mở tab mới và chế độ `"So khớp từng từ"` (`WordDiff`) giữa bài nộp và đoạn nguồn công khai.

### 2.2 So sánh phiên bản `v1 ↔ v2` (`VersionComparePanel.tsx`)
- Endpoint: `GET /api/v1/thesis/submission-versions/{version_id}/compare?other_version_id=...`
- Phân quyền: Chỉ `STUDENT`, `ADVISOR`, `FACULTY` trong phạm vi quyền của chính đồ án (`DIFFERENT_ASSIGNMENT` trả HTTP `409`; `PANEL` trả HTTP `403`).
- Cảnh báo khả năng so sánh: `CHECK_SCOPE_MISMATCH`, `CORPUS_REVISION_CHANGED`, `CONFIG_CHANGED`.
- Tính `delta_lexical_percent` và phân loại từng đoạn thành 3 nhóm: `Đã khắc phục (resolved_matches)`, `Mới phát sinh (new_matches)`, `Vẫn tồn tại (persisted_matches)`.

### 2.3 Mã toàn vẹn `report_hash` khi xem & xuất PDF/CSV
- Tập tin: [exporter.py](file:///c:/Users/admin/Downloads/DATN/backend/app/modules/ai/exporter.py)
- Hàm `compute_report_hash(report, matches)` tạo chuỗi băm **SHA-256 deterministic** từ dữ liệu báo cáo và danh sách bằng chứng đã sắp xếp chuẩn.
- Endpoint `GET /api/v1/ai/similarity-reports/{report_id}` trả `report_hash`; UI hiển thị badge SHA-256 rút gọn kèm tooltip đầy đủ.
- Endpoint `GET /api/v1/ai/similarity-reports/{report_id}/export?format=pdf|csv` trả HTTP header `X-Report-SHA256` đồng nhất và nhúng dòng `"Mã toàn vẹn SHA-256"` vào cả file CSV (UTF-8 BOM, chống CSV formula injection) và PDF tiếng Việt.
