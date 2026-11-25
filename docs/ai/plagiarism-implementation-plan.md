# Phase 0 — Khảo sát phân hệ kiểm tra tương đồng Word/PDF

**Ngày 25/11/2026 · PASS trong phạm vi khảo sát.** Căn cứ là master prompt v7.0 tại root (SHA-256 `6B24F239ACE45812194476BC41E71F9D28CB8EB40B7770E9C7A1424116D677BD`) và mã nguồn tại `ecf136b8564ab54b298d89359f882e4adc578e61`. Phạm vi bàn giao gồm bản đồ tích hợp, sai lệch, câu hỏi phê duyệt và [bằng chứng chạy baseline](test-evidence/phase-00.md). Mọi quyết định chính sách bên dưới còn mở.

## Luồng hiện hành và ranh giới ghi dữ liệu

1. SV dùng `POST /api/v1/files/upload` với multipart, category `REPORT`. Router đọc tối đa 30 MiB + 1 byte. Validator chấp nhận PDF/DOCX báo cáo tối đa 30 MiB, kiểm tra extension, MIME và cấu trúc thực. Ví dụ DOCX được kiểm CRC, đường dẫn, tối đa 1.000 entry, 100 MiB giải nén và tỷ lệ nén 100 lần. Giới hạn theo category khác nhau.
2. File service khóa actor, ghi MinIO private bằng key chứa UUID mới, lưu owner, sha256, size, trạng thái QUARANTINED cùng audit rồi commit. Nếu ghi DB lỗi, rollback và thử xóa object vừa tạo. Claim SCANNING được commit trước khi gửi bytes tới clamd bằng INSTREAM. Khi công bố kết quả, service khóa lại actor/file và so `updated_at` của claim. Scan sạch → READY, nhiễm → BLOCKED, lỗi → FAILED. `scanned_at` được đặt cho cả READY và BLOCKED.
3. SV nộp bằng `POST /api/v1/thesis/assignments/{assignment_id}/submissions` (201). `ThesisSubmissionCreate` nhận report_file_id, slide_file_id tùy chọn, product_url, github_url, commit_sha. Service khóa actor và assignment (`FOR UPDATE OF ta`), kiểm STUDENT, chủ sở hữu, ACTIVE, file của SV đúng MIME, READY và scanned_at. Bản nộp hiện có được khóa FOR UPDATE. VERIFIED/CLOSED chặn nộp lại. Service tạo hồ sơ nếu cần, cấp MAX(revision_no)+1, thêm version, cập nhật current_version_id/SUBMITTED, ghi THESIS_SUBMITTED, đọc DTO rồi commit **một lần**. Chưa thấy điều kiện deadline riêng trong hàm này. Đây là điểm đặt target và job bền vững trong tương lai, trước commit, sau khi có version ID. Worker xử lý bytes ngoài giao dịch.
4. `GET` cùng đường dẫn trả hồ sơ và danh sách version, hoặc data null nếu chưa nộp. GVHD đánh giá qua `POST /api/v1/thesis/assignments/{assignment_id}/advisor-evaluation`. Khoa dùng `POST /api/v1/reviewer-assignments` để giao GVPB độc lập, đọc current version FOR SHARE, ghi phân công và notification trong cùng transaction. GVPB lấy danh sách qua GET và gửi `POST /api/v1/reviewer-assignments/{ra_id}/evaluation`.
5. `PATCH /api/v1/thesis/submissions/{submission_id}/verify` khóa actor và hồ sơ, kiểm FACULTY trong scope và trạng thái SUBMITTED. Payload gồm decision VERIFIED/CHANGES_REQUESTED và reason 5–2.000 ký tự. Service cập nhật người/thời điểm xác minh, ghi approval_events, đọc lại và commit. API hiện hành nhận submission ID, không có expected version. Việc gắn quyết định AI vào một phiên bản cụ thể cần xử lý cả tình huống màn hình Khoa đang hiển thị phiên bản cũ.

## Khóa và phạm vi dữ liệu đã đối chiếu

| Quan hệ trong public | Bằng chứng từ backend/alembic/baseline/DA.sql |
|---|---|
| files | PK id UUID, owner_id → users.id, object_key UNIQUE, sha256 CHAR(64), size_bytes > 0. DELETED là trạng thái hợp lệ. Router file không có endpoint DELETE/thay bytes. |
| thesis_assignments | PK id UUID, FK ghép (enrollment_id, offering_id) → course_enrollments(id, offering_id), (topic_id, offering_id) → thesis_topics(id, offering_id). advisor_id → staff_profiles.user_id. enrollment.student_id → student_profiles.user_id, offering.faculty_id xác định khoa. |
| thesis_submissions | PK id UUID, assignment_id UNIQUE → thesis_assignments.id, verified_by → users.id. FK ghép (id,current_version_id) → thesis_submission_versions(submission_id,id) buộc current version thuộc hồ sơ. |
| thesis_submission_versions | PK id UUID, submission_id → thesis_submissions.id, UNIQUE(submission_id, revision_no), UNIQUE(submission_id,id). report_file_id bắt buộc và slide_file_id tùy chọn → files.id. Trigger trg_thesis_submission_ready trên liên kết file. Checksum nằm tại files. |
| reviewer_assignments | PK id UUID, assignment_id → thesis_assignments.id, reviewer_id → staff_profiles.user_id, submission_version_id → thesis_submission_versions.id. UNIQUE(assignment_id,reviewer_id,submission_version_id), trigger kiểm cùng assignment. Partial unique index uq_current_reviewer_per_assignment giới hạn một phân công ASSIGNED/IN_REVIEW mỗi assignment. |

Baseline SQL có 57 CREATE TABLE. Migration `0001_baseline` chạy DDL trên DB rỗng hoặc kiểm catalog trước khi nhận DB có sẵn. `backend/alembic/env.py` dùng advisory transaction lock, từ chối offline và gọi lại `verify_schema()`. `app/db/schema_verification.py` so manifest public và kiểm role. Manifest có 57 bảng, 596 cột, 348 constraint, 248 index, 81 trigger, 15 function, 3 extension, 0 policy; loại alembic_version. PG17 QA đã qua phép so này. Không dùng số dòng CREATE INDEX để đếm index thực vì DDL còn tạo index động và constraint.

## Bản đồ source và quyền

| Vị trí | Hành vi đã khảo sát |
|---|---|
| backend/app/main.py, core/{config,permissions,exceptions,mail,logging}.py | FastAPI đồng bộ đăng ký router và request logging. Settings không tự đọc env file. Principal kiểm session, authz_version và role còn thời hạn; lock_actor khóa users/auth_sessions và nạp lại roles. Lỗi dùng error.code/message/details/request_id và X-Request-ID. Mail dùng SMTP theo cấu hình, có TLS. |
| backend/app/modules/files/{router,service,storage,validation,scanner}.py | owned/readable kiểm đối tượng. GET download cấp ticket 60 giây; GET content kiểm lại session/quyền, trạng thái và checksum. checked_content chỉ lấy object, so độ dài và SHA-256. Worker tương lai phải kiểm riêng READY, scanned_at, quyền xử lý và checksum target. UUID/key unique ở ứng dụng chưa chứng minh Object Lock/WORM ở S3. |
| backend/app/modules/theses/{router,schemas,assignment_service,submission_service}.py và modules/internships/external_service.py | STUDENT theo enrollment; ADVISOR theo advisor_id; FACULTY theo user_roles còn hạn, faculty_id/offering_id NULL hoặc khớp; REVIEWER theo phân công. Truy cập ngoài scope đối tượng có nhánh trả 404. Role đa trị và phân công lấy từ server. |
| frontend/src/features/theses/api.ts và frontend/src/app/router.tsx | Client TypeScript dùng API thật, ProtectedRoute và RoleGuard. Giao diện là lớp điều hướng; backend kiểm quyền khi đọc/ghi. |
| frontend/src/pages/student/ThesisPage.tsx, advisor/AdvisorStudentsPage.tsx, council/ReviewerAssignmentsPage.tsx | /student/thesis tải REPORT, nộp và đọc lịch sử; /advisor/students đọc phân công và cập nhật điều kiện bảo vệ; /reviewer/assignments đọc danh sách của mình và đánh giá. React Query dùng query/mutation/invalidate. Khóa cache hồ sơ SV hiện theo assignment. |
| frontend/src/pages/faculty/{FacultyAdvisorsPage,FacultyProposalsPage}.tsx | /faculty/advisors có phân công phản biện, /faculty/proposals duyệt đề xuất. Không tìm thấy client gọi PATCH verify bài nộp ĐATN trong features/theses/api.ts hay pages/faculty. Verify điểm/thực tập là nghiệp vụ riêng. |

Danh mục tám role còn có PANEL, TRAINING, ADMIN, ENTERPRISE. Các role này tự thân không được nhánh đọc bài cuối kỳ trong _check_submission_read cho phép. Riêng ENTERPRISE có nhánh xem CV đúng đơn ứng tuyển trong file service. Với AI, đặc tả yêu cầu PANEL chỉ xem tóm tắt phiên bảo vệ được giao, TRAINING xem tổng hợp, ADMIN xem metadata vận hành, ENTERPRISE bị từ chối. Đây là phạm vi thiết kế chờ phê duyệt. Không suy rộng quyền file hiện hữu sang kho nguồn.

## Phụ thuộc và hạ tầng

README, docs/progress.md và docs/operations.md mô tả cách chạy riêng host, dev và datn-qa. Dùng compose.yaml với compose.qa.yaml cho QA; compose.dev.yaml gắn source dev và port khác. Compose có db PG17, minio, storage-init, migrate, api, web, clamav và mailpit. Chưa có worker AI. Lịch sử test trong progress không thay thế lần chạy này.

backend/pyproject.toml yêu cầu Python ≥3.12; requirements.lock pin FastAPI 0.162.7, SQLAlchemy 2.0.57, psycopg 3.3.9, Alembic 1.20.1, minio 7.2.20, pypdf 7.1.0, defusedxml 0.7.1, Pillow 13.0.0. pypdf đang dùng cho validation. Frontend có React 19, React Query 5, Vite, TypeScript, package-lock.json và bun.lock; baseline dùng scripts npm. tests/e2e có package/lock riêng. Không phát hiện workflow GitHub Actions, GitLab CI, Jenkinsfile hay Azure Pipelines được track ở vị trí chuẩn; scripts/run_qa_tests.py là runner cục bộ. Không cài thêm dependency.

## Sai lệch, tác động và quyết định cần phê duyệt

| Mức | Quan sát và tác động | Việc phải chốt |
|---|---|---|
| P1 | _check_submission_read và files.service.readable dùng assignment_id và status khác CANCELLED cho GVPB. GET hồ sơ trả mọi version dù phân công lưu một version. Tái sử dụng nguyên predicate có thể lộ báo cáo khác version, kể cả khi phân công COMPLETED. | Kiểm đúng submission_version_id ở từng tài nguyên AI, chốt thời điểm hết quyền, test chéo version và thu hồi. Việc thay quyền của endpoint học vụ cũ cần phê duyệt riêng. |
| P1 | File READY thể hiện đã qua scanner. Nó chưa cung cấp căn cứ đưa bài vào kho, phân loại mật, thời hạn lưu hoặc quyền xem đoạn nguồn. Checksum ở row file có thể khác snapshot lúc enqueue. | Chốt căn cứ xử lý target/nguồn, phạm vi khoa/đợt, dữ liệu nháp, quyền excerpt/export, retention từng loại, revoke và sao lưu; giữ flag OFF khi thiếu policy. |
| P1 | Nộp lại tạo phiên bản mới; API verify khóa hồ sơ nhưng yêu cầu hiện tại không định danh report/version mà người duyệt đã xem. | Chốt hành vi khi stale/partial/thiếu report, recheck cuối đợt, deadline, override có audit và phiên bản cần xác nhận; Khoa giữ quyền quyết định học vụ. |
| P2 | Service nhận slide PDF/PPTX, upload REPORT nhận PDF/DOCX, UI ghi slide PDF. Schema nhận commit_sha đến 100 ký tự, cột DB VARCHAR(64). Đây là chênh lệch contract hiện có qua đọc source. | Giữ phạm vi AI trên report_file_id PDF/DOCX; tách yêu cầu đồng bộ slide/commit_sha khỏi Phase 0. |
| P2 | Chữ ký ClamAV cũ hoặc clamd chưa sẵn sàng làm hỏng fixture dù container đã start. | Trước regression kiểm PING, VERSION và tuổi chữ ký; quy trình khôi phục đã chạy ghi ở evidence. |

Các câu hỏi học vụ còn mở gồm quota/refund bản nháp, ngưỡng học vụ nếu trường áp dụng, chính sách nguồn supersede/revoke, quyền mở tài liệu mật, có cho gửi dữ liệu ra ngoài hay không. Chốt dữ liệu được cấp phép, held-out và máy chuẩn trước khi đo độ chính xác hoặc thời gian. Chưa có phê duyệt cho xử lý dữ liệu sinh viên thực.

## Lộ trình đề xuất theo đặc tả v7.0

| Phase | File/phạm vi dự kiến | Điều kiện nghiệm thu |
|---|---|---|
| 1 | docs/ai/{domain-and-rbac,database-and-api,privacy-and-threat-model,algorithm-and-benchmark}.md | Chốt state machine, schema, API, RBAC, threat model, policy và protocol; ghi người phê duyệt/phần còn OFF. |
| 2 | backend/app/modules/ai/ (parser, chuẩn hóa, chunk), backend/tests | Unit tiếng Việt, offset, coverage, PDF/DOCX và giới hạn tài nguyên/an toàn đạt. |
| 3 | backend/alembic/versions/ mới, repository và CLI dry-run | Migration schema ai trên PG17, ràng buộc/revision/snapshot và verify_schema public đạt. |
| 4 | Matcher/scorer, backend/scripts/evaluate_plagiarism.py và fixtures | Held-out theo nhóm nguồn; exact recall ≥95%, near-exact F1 ≥85%, same-topic FPR ≤5%, invariant 100%; đo retrieval và benchmark engine. |
| 5 | Worker, queue, compose.yaml/QA, tests tích hợp | PG/MinIO/ClamAV thật, lease/fencing, crash/retry, quota và finalize nguyên tử đạt. |
| 6 | Router/service AI, theses/submission_service.py, cấu hình server | API/transaction, concurrent version, tám role, privacy/export và verify flag ON/OFF đạt. |
| 7 | features/theses/api.ts, các trang role và router | Typecheck, build, unit, browser E2E với API/DB thật; kiểm đổi role và version. |
| 8 | docs/ai/runbook.md, regression, E2E, benchmark, backup/restore QA | Gate MVP đầy đủ, lexical 100 trang ≤15 giây và RAM ≤512 MB theo protocol được duyệt, UAT có xác nhận. |
| 9, 10a–c | Migration semantic riêng; OCR/DOC, LLM, web tùy phê duyệt | Sau nghiệm thu MVP; đánh giá riêng chất lượng, chi phí, hiệu năng, bảo mật và quyền nguồn của từng mở rộng. |

## Phase 1 — Thiết kế cho QA

Người dùng đã cho phép Phase 1 và chọn QA chỉ bằng tài liệu tự tạo. Nghiệp vụ AI trên dữ liệu thật giữ OFF tới khi trường phê duyệt. Bốn tài liệu thiết kế và bằng chứng nằm tại:

- [Vòng đời, quota, verify và phân quyền tám vai trò](domain-and-rbac.md)
- [ERD, transaction và API mục tiêu](database-and-api.md)
- [Quyền xử lý, retention và threat model](privacy-and-threat-model.md)
- [Thuật toán và protocol benchmark](algorithm-and-benchmark.md)
- [Kết quả đối chiếu, kiểm thử và gate Phase 1](test-evidence/phase-01.md)

Phase 2 dành cho parser, chuẩn hóa, offset, coverage và isolation trên fixture tự tạo, sau xác nhận riêng. Chính sách xử lý dữ liệu thật, thời hạn lưu, tài liệu mật, quyền excerpt, đối soát cuối đợt, ngưỡng học vụ, override và egress thuộc thẩm quyền của trường.

## Phase 2 — Trích xuất, chuẩn hóa và cô lập parser

Đã triển khai trên fixture tự tạo. Lượt QA cuối đạt 56 test gồm parser, tích hợp container và hồi quy DATN. [Hướng dẫn chạy và bằng chứng Phase 2](test-evidence/phase-02.md).

## Phase 3 — PostgreSQL và kho đối chiếu

Migration 0002_ai_corpus, staging/publish, revision/snapshot, revoke và CLI dry-run đã chạy trên QA. Gate PARTIAL vì verify_schema nghiêm ngặt từ chối catalog của bản phục hồi pg_dump dù phép đối chiếu chuẩn hóa đạt. [Kết quả và cách tái hiện](test-evidence/phase-03.md).

Đã vượt gate bằng quy trình tạo schema đúng với Alembic và phục hồi data-only. Diễn tập replay thu hồi sau backup đạt trên fixture SQL, giữ verify_schema nghiêm ngặt. [Bằng chứng bổ sung](test-evidence/phase-03.md#kiểm-tra-bổ-sung-trước-phase-4).

## Phase 4 — Đối chiếu lexical

Đã kiểm engine lexical và truy hồi qua PostgreSQL. Held-out tổng hợp và benchmark tham chiếu 1.000 tài liệu đạt. Phép thử mở rộng 10.000 tài liệu trong RAM ghi OOM. [Bằng chứng Phase 4](test-evidence/phase-04.md).

## Phase 5 — Hàng đợi và worker QA

Queue PostgreSQL, lease/fencing, xử lý dependency, quota và parser ngoại tuyến đã chạy trên stack QA. [Bằng chứng Phase 5](test-evidence/phase-05.md) · [Runbook worker QA](runbook.md).

## Phase 6 — API nghiệp vụ

API nộp, precheck, recheck, quyền theo version, review, export và vòng đời nguồn đã tích hợp vào backend QA. Feature trên dữ liệu thật vẫn OFF. [Bằng chứng Phase 6](test-evidence/phase-06.md).

## Phase 7 — Giao diện theo vai trò

Giao diện sinh viên, GVHD và GVPB mở báo cáo trong ngữ cảnh phiên bản bài nộp. Khoa có màn hình theo đợt, quản lý kho và tác vụ, gửi kết luận, xuất báo cáo và gắn phiên bản cho Hội đồng. Phòng Đào tạo xem thống kê theo ngưỡng công bố. Quản trị hệ thống xem metadata vận hành. [Bằng chứng Phase 7](test-evidence/phase-07.md).

Gate Phase 7 PASS trên QA. Typecheck và build đạt, 8 test frontend và 90 test trong bộ QA đạt, gồm E2E Edge với API và worker thật. Dữ liệu thật tiếp tục OFF.

## Phase 8 — Nghiệm thu MVP

Checkpoint **PARTIAL**. Hồi quy cuối đạt 272 test backend gồm Edge cho AI. Bộ Edge DATN hoàn thành 14 kịch bản và diễn tập phục hồi PostgreSQL/MinIO với revoke đạt trên QA. Benchmark thăm dò PDF 100 trang, kho 1.000 tài liệu có p95 7,8765 giây qua 20 lượt warm. Gate MVP yêu cầu benchmark đúng cấu hình tham chiếu, phê duyệt của trường và UAT do người có quyền xác nhận. Dữ liệu thật tiếp tục OFF. [Bằng chứng Phase 8](test-evidence/phase-08.md).
