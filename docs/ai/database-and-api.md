# Mô hình dữ liệu và contract API — Phase 1

Thiết kế cho các phase sau. Hai endpoint nộp và verify đã tồn tại trong backend/app/modules/theses/router.py. Các bảng ai và các endpoint similarity dưới đây là đề xuất kỹ thuật, chưa được deploy. Mục tiêu tương thích PostgreSQL 17 và FastAPI đồng bộ.

Phase 3 đã áp dụng migration 0002_ai_corpus cho kho và các ràng buộc lõi trên PostgreSQL QA. Các bảng bổ sung phục vụ UI, request replay và binding hội đồng sẽ theo phase tích hợp tương ứng. [DDL và kiểm thử Phase 3](test-evidence/phase-03.md).

## ERD và ràng buộc

```mermaid
erDiagram
  THESIS_ASSIGNMENTS ||--o{ TARGETS : "bản nháp hoặc chính thức"
  THESIS_SUBMISSION_VERSIONS o|--o| TARGETS : "version chính thức"
  FILES ||--o{ TARGETS : "bytes đã quét"
  TARGETS o|--o{ DOCUMENTS : "nguồn được phép hoặc seed riêng"
  DOCUMENTS ||--o{ DOCUMENT_CHUNKS : "index revision"
  CORPUS_SNAPSHOTS ||--o{ SNAPSHOT_MEMBERS : "tập nguồn cố định"
  DOCUMENTS ||--o{ SNAPSHOT_MEMBERS : "version của index"
  TARGETS ||--o{ JOBS : "check theo generation"
  JOBS ||--o| SIMILARITY_REPORTS : "finalize một lần"
  CORPUS_SNAPSHOTS ||--o{ SIMILARITY_REPORTS : "đối chiếu"
  SIMILARITY_REPORTS ||--o{ SIMILARITY_MATCHES : "bằng chứng"
  SIMILARITY_REPORTS ||--o{ SIMILARITY_REVIEWS : "giải trình và kết luận"
```

ERD thể hiện nhánh CHECK; job INDEX chỉ cần document. Dùng schema-qualified FK. PK thực thể mới UUID; counter/generation/revision BIGINT ≥ 0, timestamp TIMESTAMPTZ, digest SHA-256 CHAR(64) kiểm hex, khoảng nửa mở [start,end). Mỗi bản ghi có created_at. FK tới dữ liệu học vụ dùng RESTRICT; dọn theo thứ tự con trước cha trong schema ai. Không cascade từ nghiệp vụ AI sang public. Các bảng dưới đây đều thuộc ai.

| Bảng | Khóa, cột và invariant thiết kế |
|---|---|
| targets | assignment_id → public.thesis_assignments.id, submission_version_id nullable → public.thesis_submission_versions.id, file_id → public.files.id, owner_id → public.users.id, faculty_id → public.faculties.id, offering_id → public.course_offerings.id; type, checksum, processing_basis, policy_revision, expires_at. DRAFT iff version NULL. UNIQUE version WHERE version IS NOT NULL. Trigger kiểm report_file/version/submission/assignment, owner/enrollment/khoa/đợt; khóa row file và so checksum tại insert. Bất biến sau tạo. |
| documents | source_type SUBMISSION_VERSION/CORPUS_SEED; FK version/target hoặc seed_file_id, owner nếu có, faculty/offering, checksum, active, index_status, published_revision, scope, căn cứ/evidence_ref, allowed_scope, confidentiality, expiry/revoked_at. CHECK nguồn seed và version loại trừ nhau, cấm draft. Lịch sử trong khoa không đòi offering làm khóa scope. Partial unique một nguồn active theo assignment/phạm vi hiện hành. |
| document_chunks | FK document_id, UNIQUE(document_id,index_revision,chunk_index), location, block/page, token/char span, mapping bản gốc, hashes BIGINT[], token_count. Staging chỉ đọc được sau publish revision. Bản nháp dùng artifact tạm có TTL và ACL chủ sở hữu, tách khỏi bảng truy hồi corpus. |
| corpus_revisions, corpus_snapshots, snapshot_members | UNIQUE NULLS NOT DISTINCT (scope_kind, faculty_id, offering_id) cho revision. Snapshot lưu cả hai revision, captured_at, expiry sớm nhất, counters, policy/config. Membership PK(snapshot_id,document_id), checksum, version, index_revision, FK snapshot/document. Một transaction repeatable-read ngắn để lấy revision, membership, counters cùng lát cắt. |
| jobs | type, target_id/document_id theo type, depends_on → jobs.id, requested_by → public.users.id hoặc service principal có audit, generation, profile/config, checksum, status, attempts, available/lease timestamps, token, priority, error_code. UNIQUE(target_id,generation) cho CHECK; UNIQUE(document_id,index_revision) cho INDEX. Initial check unique theo version + config + trigger_kind AUTO. Lease token chỉ có hiệu lực ở RUNNING. |
| requests, request_items | UNIQUE(actor,action,idempotency_key); payload_digest chuẩn hóa bỏ thứ tự object keys, giữ nội dung/đích. Lưu outcome từng item để replay batch, kể cả lỗi. Ràng buộc độc lập cho reconcile theo offering + revision-set + version. Request đã dùng key không tái sử dụng cho payload khác trong cửa sổ replay được công bố. |
| precheck_quota, precheck_ledger | PK(assignment_id,owner_id); limit, reserved, charged không âm, tổng ≤ limit. Ledger job_id UNIQUE, FK quota, state RESERVED/CHARGED/RELEASED, lý do/time settlement. Lock quota trước khi cấp lượt, finalize khóa job và row quota trong transaction ngắn. |
| similarity_reports | job_id UNIQUE, target_id + generation UNIQUE và FK khớp job, snapshot_id, version hoặc NULL theo target, checksum, thuật toán/parser/tokenizer/model revision, config_hash, policy, từng stage, counters, percentages NUMERIC nullable trong [0,100]. CHECK matched ≤ eligible, semantic_only ≤ eligible − lexical_matched; khi N=0 cả hai tỷ lệ NULL. Score và denominator bất biến. |
| similarity_matches | FK report, source document, source index revision thuộc snapshot, type, alignment_score [0,1], hai đầu block/char/token span, danh sách đoạn con thực khớp, số token, excerpt giới hạn. CHECK end > start, count > 0; unique bằng khóa report/source/revision/type/vị trí đã chuẩn hóa để chống overlap. |
| similarity_reviews | report_id, version và target khớp report, actor_id → public.users.id, role, action, comment/conclusion, supersedes_id UNIQUE → cùng report/action. INSERT-only qua role ứng dụng; quản trị retention tách quyền. |
| report_lifecycle, target_state | Đánh dấu stale/redaction, lý do và thời điểm riêng. Row target_state khóa để cấp generation, latest attempt, latest usable, report có kết luận; mọi pointer phải cùng target. Recheck lỗi không xóa pointer usable. |
| panel_version_bindings, audit_events | Binding (schedule_id → public.defense_schedules.id, version_id) xác nhận đúng assignment bởi Khoa, lưu actor/time, phiên supersede; tối đa một binding hiện hành mỗi lịch. Trong QA chỉ dùng fixture có binding. Audit append-only lưu actor/action/scope/request_id, reason_code và object nội bộ, giới hạn nội dung. |

Index B-tree scope+active+expiry, version/checksum, (target,generation DESC), (report,source), (report,created_at,id); GIN fingerprints trên chunk. Partial index job QUEUED(priority,next_run_at,id) và RUNNING(lease_expires_at). Chuẩn hóa một tên next_run_at cho thời điểm claim. Dùng EXPLAIN (ANALYZE, BUFFERS) trên QA ở Phase 3/4, kiểm cardinality, IO và kích thước. Migration mới sau 0001_baseline, giữ verify_schema public, kiểm thêm catalog schema ai, thử tạo mới/adopt/restore. Rollback vận hành tắt flag, ngừng claim, giữ evidence; migration phá hủy dữ liệu cần phương án backup đã nghiệm thu. pgvector và bảng embeddings thuộc migration riêng sau MVP.

## HTTP và OpenAPI mục tiêu

Phase 6 đã đăng ký đủ các route của bảng bên dưới trên API QA. OpenAPI được phục vụ tại /openapi.json. Bổ sung PUT /api/v1/ai/panel-bindings/{schedule_id} cho Khoa với body version_id. Endpoint kiểm đúng lịch và assignment trước khi cấp PANEL quyền xem phần tóm tắt. Auto-check trả similarity.state QUEUED và job_id nếu đủ điều kiện QA, POLICY_BLOCKED nếu thiếu căn cứ. Verify gate dùng expected_revisions dạng active/historical. Export đồng bộ báo EXPORT_LIMIT khi có hơn 100 match. [Bằng chứng API QA](test-evidence/phase-06.md).

Các route nghiệp vụ AI dùng bearer access token qua require_principal như route nộp hiện tại. Cookie refresh thuộc /api/v1/auth và đi qua require_same_origin.

Prefix /api/v1. Dùng Principal và DomainError hiện có. Thành công JSON bọc data, danh sách thêm meta.page/page_size/total (1, 25 mặc định; tối đa 100). Lỗi dùng error.{code,message,details,request_id}. Mutation có cookie dùng kiểm Origin/CSRF hiện hành; reject trường lạ. UUID từ client chỉ là tham chiếu, luôn lookup và kiểm scope. 401 thiếu phiên, 403 sai vai trò/tính năng bị policy chặn, 404 ngoài scope, 409 xung đột/quota/state, 422 input, 429 rate/cooldown có retry_after, 503 dependency tạm lỗi. Khai báo /ai/jobs/failed trước /ai/jobs/{job_id}. Tạo OpenAPI từ router thực ở Phase 6; kiểm schema DTO theo role bằng test.

| Method/path | Request | Response và quyền |
|---|---|---|
| POST /thesis/assignments/{assignment_id}/submissions | ThesisSubmissionCreate hiện có | 201 DTO cũ; thông tin AI bổ sung tùy chọn. Actor và giao dịch theo luồng SV đã audit. |
| PATCH /thesis/submissions/{submission_id}/verify | decision/reason; QA gate ON thêm expected_version_id, expected_report_id, expected_generation và expected_revisions | 200 DTO học vụ; FACULTY. 409 khi refresh cần thiết. |
| POST /thesis/assignments/{assignment_id}/similarity-precheck | file_id, header Idempotency-Key bắt buộc | 202 job_id, state, remaining; SV. Replay trả cùng outcome. |
| GET /thesis/assignments/{assignment_id}/similarity-prechecks | page/page_size | 200 quota, lịch sử draft của SV theo trang. |
| GET /thesis/submission-versions/{version_id}/similarity-report | version | 200 latest_attempt, latest_usable_report, concluded_report và freshness, nullable theo trạng thái. PANEL chỉ DTO summary qua binding. |
| GET /thesis/submission-versions/{version_id}/similarity-reports | page/page_size | 200 lịch sử generation chính thức trong scope của SV/GVHD/GVPB/Khoa. |
| GET /ai/similarity-reports/{report_id} | report | 200 DTO theo [ma trận quyền](domain-and-rbac.md); draft chỉ chủ sở hữu. |
| GET /ai/similarity-reports/{report_id}/matches | type, nhãn nguồn trong report, page/page_size | 200 spans/matches đã lọc; total sau ACL. PANEL, TRAINING, ADMIN bị từ chối. |
| GET /ai/jobs/{job_id} | job | 200 trạng thái/progress/error_code đã lọc; quyền theo target hoặc vận hành metadata. |
| GET /ai/jobs/failed | scope được cấp, page/page_size | 200 lỗi sanitized cho ADMIN hoặc Khoa trong scope, draft chỉ metadata tối thiểu cho vận hành. |
| POST /ai/jobs/{job_id}/retry | reason, Idempotency-Key | 202 job_id; kiểm ủy quyền vận hành, budget và loại lỗi, không tạo generation mới. |
| POST /ai/similarity-reports/{report_id}/reviews | action, text, supersedes_id tùy chọn, Idempotency-Key | 201 review_id, role, created_at; action phù hợp role và version. |
| GET /ai/corpus | faculty/offering/status, page/page_size | 200 metadata các nguồn do Khoa quản lý. |
| POST /ai/corpus/seed | file_id, scope, policy_revision, basis/evidence_ref, confidentiality, expiry, Idempotency-Key | 202 document_id, index_job_id; Khoa kiểm quyền sử dụng file, căn cứ, policy, scope và READY. |
| DELETE /ai/corpus/{doc_id} | reason và Idempotency-Key | 200 trạng thái REVOKED và cleanup pending; Khoa, replay an toàn. |
| POST /ai/similarity-checks/recheck | version_ids, reason, Idempotency-Key | 202 batch và items {version_id,job_id hoặc code,retry_after}; vượt 50 → 422 toàn request, item ngoài scope trả mã mờ. |
| POST /ai/similarity-checks/reconcile-offering | offering_id, reason, Idempotency-Key | 202 batch/generation hoặc 409 INDEX_PENDING kèm counters thuộc scope; Khoa. |
| GET /ai/similarity-reports/{report_id}/export | format=pdf hoặc csv | 200 stream, Cache-Control: no-store, cùng ACL/DTO như report, Khoa theo scope; QA mặc định chỉ export chính thức. |
| GET /ai/statistics | scope, cửa sổ thời gian trong whitelist | 200 aggregate đã suppression; TRAINING/Khoa theo [quyền riêng tư](privacy-and-threat-model.md). |
| GET /ai/operations/status | không có | 200 health/queue/flag metadata đã lọc cho ADMIN. |

Report detail có profile, generation, thời điểm chụp kho, số nguồn đủ điều kiện/READY/pending/lỗi/đã kiểm, coverage, eligible/excluded/matched, lexical_percent, semantic_only_percent nullable, stage statuses, warnings, phiên bản cấu hình được phép công khai. DTO nguồn được chiếu riêng; mã nội bộ để truy hồi không đưa vào response chung. Danh sách dùng thứ tự ổn định theo generation hoặc (created_at,id).

UI tích hợp theo source Phase 0. SV dùng ThesisPage; GVHD dùng AdvisorStudentsPage; GVPB dùng ReviewerAssignmentsPage với version được giao; Khoa bổ sung màn hình report/verify thay vì dùng màn hình điểm thực tập. Query key gồm session/role, version/target/report và filter; polling có backoff, dừng ở terminal/unmount. Invalidate khi submit/terminal/review, xóa cache và hủy request đang chạy khi đổi người dùng/role. Phân biệt null, 0, PARTIAL, STALE và lần kiểm mới lỗi; highlight dùng JSX text và offset theo block. Không hiển thị nút recheck cho giảng viên.

## API hỗ trợ giao diện Phase 7

| API | Phạm vi và dữ liệu |
| --- | --- |
| `GET /api/v1/ai/faculty/offerings` | Danh sách đợt phân trang theo quyền Khoa đang có hiệu lực. |
| `GET /api/v1/ai/faculty/submissions?offering_id=…` | Phiên bản hiện hành của bài nộp có tệp trong allowlist QA, phân trang và lọc `state`. Tham số `assignment_id` trả danh sách phiên bản QA của phân công thuộc đợt. |
| `GET /api/v1/ai/panel-bindings/{schedule_id}/summary` | Chỉ vai trò Hội đồng có phân công đang hiệu lực. DTO tóm tắt cho đúng phiên bản đã gắn. Trả `NOT_RUN` nếu phiên chưa gắn hoặc nằm ngoài phân công. |
| `GET /api/v1/ai/corpus?scope=…` | Lọc nguồn đang thuộc đợt hoặc kho lịch sử của Khoa, trong quyền hiện tại của người gọi. |

API tóm tắt phiên bản cho Khoa có thêm `verify_requires_review` để giao diện hiển thị đúng điều kiện xác minh. Backend vẫn kiểm quyền và điều kiện nghiệp vụ khi ghi. Toàn bộ API trên dùng gate QA và `Cache-Control: no-store`.
