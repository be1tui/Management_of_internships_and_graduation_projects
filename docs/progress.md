# Tiến độ triển khai DATN

## Phân hệ kiểm tra tương đồng Word/PDF — 25/11/2026

Phase 6 tích hợp API vào giao dịch học vụ và worker, gồm kiểm quyền theo version, verify có điều kiện, xuất báo cáo và redaction khi thu hồi nguồn. [Bằng chứng Phase 6](ai/test-evidence/phase-06.md).

Phase 5 đã triển khai PostgreSQL queue và worker trên QA tự tạo, gồm lease/fencing, phục hồi, dependency và quota. [Bằng chứng Phase 5](ai/test-evidence/phase-05.md).

Phase 4 đã triển khai engine lexical và truy hồi ứng viên theo snapshot PostgreSQL. Tập held-out tổng hợp và phép đo engine tham chiếu 1.000 tài liệu đạt. Phép thử 10.000 tài liệu trong RAM ghi OOM. [Bằng chứng Phase 4](ai/test-evidence/phase-04.md).

Phase 3 áp dụng migration ai trên QA, hoàn tất vòng đời kho và CLI dry-run. 62 test backend và 8 test frontend đạt. Gate PARTIAL do verify_schema nghiêm ngặt sau pg_restore còn lỗi biểu diễn catalog. [Bằng chứng Phase 3](ai/test-evidence/phase-03.md).

Phase 2 đã triển khai parser PDF/DOCX, chuẩn hóa tiếng Việt, ánh xạ vị trí và chạy cô lập trong Docker QA. Lượt cuối đạt 56 test backend và 8 test frontend. [Bằng chứng Phase 2](ai/test-evidence/phase-02.md).

Phase 1 đã lập thiết kế nghiệp vụ, phân quyền, schema/API, quyền riêng tư và benchmark cho QA bằng tài liệu tự tạo. Toàn bộ nghiệp vụ AI trên dữ liệu thật giữ OFF chờ trường duyệt. [Bằng chứng và trạng thái gate](ai/test-evidence/phase-01.md).

## Trạng thái ngày 15/11/2026

Chưa hoàn chỉnh V1; chưa được nghiệm thu. Không có backend ở baseline.

| Phase | Trạng thái | Kết quả / phần còn lại |
|---|---|---|
| 0 — Kiểm kê | DONE (kiểm kê tĩnh) | 100 source, 50 trang, 89 API, 57 bảng; ma trận và SHA256 baseline; còn kiểm chứng từng use case trong phase triển khai |
| 1 — DB/lõi/Docker | IN_PROGRESS | Docker QA PG17/MinIO/API/Nginx/Mailpit health và restart/persistence PASS; còn backup/restore và nghiệm thu deploy |
| 2 — Auth/học vụ | IN_PROGRESS | Đã test auth/học vụ/hồ sơ, cấp-thu hồi role/scope/thời hạn và mời tài khoản qua UI; còn đối chiếu nốt V1, chuyển lớp/khoa và kiểm thử auth concurrency/các form còn thiếu |
| 3 — File | IN_PROGRESS | 3A file/CV, 3B giấy tiếp nhận, 3C hồ sơ cuối kỳ EXTERNAL/report/evidence/phiếu bằng file_id và ACL Khoa; còn file_id ĐATN/biên bản, ACL DN/GVHD/hội đồng và race/retention |
| 4 — DN/thực tập | IN_PROGRESS | EXTERNAL: request/placement/hồ sơ cuối kỳ/phiếu và TT APPROVED nội bộ đã có API/UI; PARTNER/member/posting/quota/transfer, rubric/correction và tổng hợp/công bố còn thiếu |
| 5 — Đồ án | TODO | Proposal/weekly/submission versions, phản biện |
| 6 — Hội đồng/điểm | TODO | Lịch đồng thời, rubric, khóa/công bố/phúc khảo |
| 7 — Hỗ trợ | IN_PROGRESS (một phần) | Notification owner/audit/admin health đã có; dashboard SQL/export/backup còn TODO |
| 8 — E2E | IN_PROGRESS (một phần) | Đã cắt mock entry và E2E admin/training; 6 role và workflows V1/persistence còn TODO |

## Git và dữ liệu gốc

- Nhánh main chưa có commit khi bắt đầu; `.env.example`, `.gitignore`, README, 3 tài liệu hướng dẫn, docs/nguon và frontend là dữ liệu người dùng untracked.
- Không tự commit các file gốc. Chỉ stage file mới do phiên tạo. Không push.
- Không đọc/ghi giá trị SMTP nhạy cảm vào log, không commit `.env`. Không chạy DROP/TRUNCATE/down -v.
- Baseline: `docs/architecture/baseline-sha256.json`; generator: `python scripts/audit_repository.py` (chỉ chạy lại khi muốn cập nhật baseline, không ghi đè bằng source đã sửa).

## Kiểm thử baseline phiên đầu (lịch sử)

- `npm.cmd run lint` tại frontend: PASS.
- `npm.cmd run build`: PASS, cảnh báo bundle >500kB.
- `npm.cmd test`: FAIL trước khi chạy testcase (`tsx`/uv_os_get_passwd ENOMEM trong môi trường restricted).
- `docker info`: BLOCKED, named pipe docker_engine không tồn tại.
- `pg_isready localhost:5432`: server host đang chạy; không kết nối sửa database này.

## Bước tiếp theo

Không làm lại auth/baseline/học vụ/hồ sơ/role-scope-thời hạn/invitation đã kiểm thử. Đối chiếu nốt yêu cầu V1 của Phase2 và tiếp tục Phase3 file bytes/scanner/download trước các form Phase4–6. Chuyển lớp/khoa, auth concurrency/các form và browser XLSX còn cần nghiệm thu. Không tạo user demo trong app DB.

## Lát cắt Phase 1 đã code và kiểm thử

- Baseline Alembic giữ nguyên 57 bảng/role-only seed, transactional advisory lock; adoption so khớp columns/types/defaults, constraints, indexes, triggers, functions, RLS/policies và extensions trước khi ghi revision. Downgrade phá dữ liệu bị chặn.
- SQLAlchemy mapping phản chiếu đầy đủ 57 bảng (lazy), Session/request; exception envelope, request ID/log không body/token, pagination giới hạn.
- Route đã hoạt động trong test: GET /health/live, GET /health/ready (503 chính xác khi storage chưa có), unknown route 404 chuẩn; chưa có API nghiệp vụ.
- Compose PostgreSQL17/MinIO/private initializer/migrate/API/web/Mailpit dev; Dockerfiles, Nginx SPA/proxy, requirements lock và npm lockfile. Frontend UI chưa thay.
- `pytest -q`: 12 PASS trên cluster test PG18 riêng 127.0.0.1:55432. Xác minh DB rỗng không sinh nghiệp vụ, repeat upgrade, adoption giữ sentinel, drift bị chặn, ORM đủ 57 bảng.
- `ruff check backend`: PASS. `docker compose config --quiet` cả production/dev: PASS. Docker runtime/PG17/storage/E2E/restore: NOT_RUN/BLOCKED daemon.
- Commit kiểm kê: `0125e21`. Xem `docs/operations.md` để chạy Windows/Docker và tiếp tục test.

## Lát cắt Phase 2A — auth/tài khoản

- JWT Argon2id, session hash trong PostgreSQL, refresh rotation giữ hash cũ theo family để phát hiện reuse; thu hồi ngay ở mỗi request, account lockout và IP rate limit qua DB.
- API thật: POST /api/v1/auth/{login,refresh,logout,logout-all,forgot-password,reset-password,accept-invitation,confirm-email-change}; GET/PATCH /api/v1/me; GET/PATCH /api/v1/me/settings; POST /api/v1/me/{change-password,request-email-change}; GET /api/v1/me/sessions; DELETE /api/v1/me/sessions/{id}.
- Admin: GET /api/v1/admin/users (phân trang/tìm kiếm server), POST /admin/users/invite, POST /admin/users/{id}/resend-invite, PATCH /admin/users/{id}/status, GET /admin/audit-logs, GET /admin/system-health. Không cho DN đăng ký tự do.
- GET /api/v1/notifications và PATCH /notifications/{id}/read chỉ đúng recipient. Admin health phản ánh kiểm tra DB/storage thật, chưa có backup job nên không có record backup.
- Bootstrap admin đầu tiên: `python scripts/bootstrap_admin.py` trong backend; nhập password ẩn, không credentials hardcode; không chạy bootstrap trên app DB trong phiên này.
- SMTP gửi thực qua thư viện chuẩn; test server SMTP TCP cô lập xác nhận nhận thư. Token reset 20 phút một lần; email mới chỉ đổi sau xác minh và cảnh báo mailbox cũ. Mail failure rollback invite, không báo gửi thành công giả.
- Frontend entry point không còn cài mock; Axios luôn dùng API thật và CSRF header; Vite proxy; bỏ demo login/token fallback, settings chỉ lưu trường có trong SQL; nút cấu hình hệ thống chưa có API không báo thành công.
- Vì file frontend gốc là untracked của người dùng, source sửa trực tiếp nhưng **không stage nguyên file**; commit `docs/changes/phase2-frontend.patch` và script áp dụng an toàn. Nguồn gốc vẫn ở working tree. Không chạy lại audit generator để tránh ghi đè baseline SHA.
- Test: **30 pytest PASS**, **8 test TS PASS** (escalation giải quyết tsx ENOMEM), typecheck/build PASS; Edge headless qua Vite → FastAPI → PostgreSQL kiểm đăng nhập admin, list user, lưu phone/reload, refresh HttpOnly, không token storage; mọi dữ liệu E2E rollback.
- Giới hạn: chưa test browser đủ 8 role hoặc mọi auth form, chưa test Docker/SMTP deploy, phân trang FE vẫn còn client DataTable cần nối server; không coi Phase 2 toàn bộ DONE.
- Commit hạ tầng: `8f3b3e7`. Tiếp theo danh mục học vụ và eligibility/import có preview trước commit.

## Lát cắt Phase 2B — học vụ, eligibility và ghi danh

- API `/api/v1/academic`: GET catalog; POST faculties/programs/classes/terms/students/staff; GET/POST offerings; PATCH offerings/{id}/status; POST policies; GET enrollments; POST enrollments/import và enrollments/import-file; GET eligibility; POST eligibility/import; PATCH eligibility/{id}/review; GET eligibility/me.
- Scope TRAINING lấy từ roles trong DB theo khoa/đợt/thời hạn, không tin role/query frontend. Danh mục khác khoa không lộ; scoped trainer không tự tạo khoa toàn trường. ADMIN không tự có quyền học vụ.
- Hồ sơ sinh viên tạo từ mã/email/lớp chính thức qua API, user INVITED và SMTP thực; tạo staff từ user có vai trò cán bộ đúng khoa. Không tạo user/profile mới từ file ghi danh thiếu email xác minh.
- Đợt DRAFT → OPEN → ACTIVE → CLOSED → ARCHIVED có expected_status, reason, approval; ACTIVE cần policy. Policy Decimal, tổng trọng số chính xác 1, version mới, bản ACTIVE cũ FROZEN, không sửa nội dung bản cũ.
- CSV UTF-8 và XLSX thực (3 cột text mã SV/họ tên/lớp, không header; 1–500 dòng, tối đa 2 MB). Parser server hỗ trợ BOM/quoted commas; chặn công thức, macro/external links và ZIP quá ngưỡng. Không sinh dữ liệu từ SAMPLE_CSV.
- Preview không ghi DB. Token ký 10 phút gắn actor/authz_version/payload và trạng thái nguồn; commit khóa offering/profile theo thứ tự cố định, kiểm lại eligibility và dữ liệu. Payload bị sửa/preview stale bị từ chối. Toàn file atomic, không tạo user bịa cho mã chưa tồn tại.
- Eligibility APPROVED/OVERRIDDEN mới tạo enrollment ACTIVE, có reason/reviewer/audit; DB trigger và partial unique còn nguyên. Học lại tăng attempt, giữ lịch sử/user cũ. Import lặp có preview mới bỏ qua enrollment đang ACTIVE.
- 4 file FE Đào tạo nối API thật qua `docs/changes/phase2b-frontend.patch`; layout/CSS giữ nguyên. UI chọn khoa/học kỳ/đợt thật; thêm thao tác trạng thái theo ApprovalModal hiện có; policy gửi offering_id; import preview server, không split CSV trên trình duyệt.
- Kiểm thử: **46 pytest PASS** (13.30s), **8 test TS PASS**, lint/build PASS. Edge headless admin + training PASS: tạo đợt UI → OPEN → ban hành policy → ACTIVE → eligibility API → preview/commit CSV UI; DB xác minh enrollment/policy/status, rollback toàn bộ fixture.
- `docs/api/coverage.md`: **30/92** lời gọi FE hiện có method/path backend khai báo, **62 thiếu**. Con số này không phải nghiệm thu. Backend có thêm API học vụ chưa có wrapper UI đầy đủ.
- README ban đầu trống; nay có hướng dẫn chạy mới do phiên tạo, được commit. Tài liệu/mã FE gốc khác vẫn untracked theo quy tắc bảo toàn nguồn ban đầu.

## Trạng thái tiếp tục chính xác

1. Không viết lại baseline/auth/học vụ đã test. Đọc progress, operations, coverage và acceptance-matrix; `git log --oneline` để lấy SHA Phase 2B.
2. Phase2C/2D/2E và tạo/xem danh mục Phase2F đã kiểm thử. Tiếp tục sửa/xóa danh mục có kiểm soát, UI hồ sơ, quản lý role/phạm vi và invitation UI, concurrency/auth forms; cán bộ hiện cấp qua invite/profile API, chưa có bulk staff UI. Các DataTable nghiệp vụ khác nối server khi API tương ứng được triển khai.
3. Phase 3: multipart bytes → MinIO private → scanner thực/quarantine → files metadata → authorization download. Không đánh READY khi chưa scan; sửa file_id trong mọi form sau khi endpoint này thực sự hoạt động.
4. Tiếp tục Phase 4–8 đúng đặc tả: partnership/tuyển dụng/quota/placement, hồ sơ cuối kỳ, đề tài/versions/tuần/phản biện, hội đồng/lịch/rubric/điểm/khóa/công bố/phúc khảo, dashboard/export/backup restore.
5. Docker đã truy cập được trong phiên tiếp theo. QA datn-qa đã build/up/PG17/MinIO/restart/persistence PASS; chưa diễn tập backup/restore hoặc nghiệm thu production.
6. Source gốc `.env.example`, `.gitignore`, hướng dẫn, docs/nguon, frontend/src/package/vite... vẫn untracked. Chỉ commit patch thay đổi của phiên; không `git add .`. `.env` và `.env.*` thật không được commit.
7. `scripts/connect_frontend_auth.py` và `connect_frontend_academic.py` có kiểm tra baseline để tránh ghi đè source thay đổi. Không chạy lại sau khi sửa tay thêm; merge patch theo pha. Không chạy audit_repository.py lên source đã thay vì sẽ đổi baseline.
8. Test cluster riêng: chạy lại start_test_postgres.py nếu đã dừng; tests dùng datn_tests/datn_adopt trên :55432, mọi fixture rollback. Không dùng DB host :5432. Cần quyền chạy DLL/mạng ngoài sandbox cho pytest/Edge trên máy này; không nới kiểm thử để né lỗi môi trường.

**Chưa nghiệm thu V1. Các module bắt buộc Phase 3–6 và phần còn thiếu Phase 2/7/8 vẫn phải hoàn thành.**

## Chốt trạng thái phiên trước (437cd83)

- Local commits: `0125e21` kiểm kê; `8f3b3e7` baseline/lõi/Docker config; `928a190` auth; `e4543dc` học vụ/eligibility/import CSV-XLSX.
- Đã xác minh sau tất cả pytest/E2E: schema khớp baseline, cả 56 bảng ngoài roles đều có 0 bản ghi, roles đúng 8 dòng trong DB test. Không còn fixture user/session/audit trong DB test.
- Cluster PostgreSQL test `tests/.runtime/pgdata` trên :55432 đã **dừng** an toàn, không xóa dữ liệu. Chạy start_test_postgres.py trước khi test lại. PostgreSQL host :5432 không bị dừng/sửa.
- Không có thay đổi tracked/staged còn sót sau commit chức năng. Working tree còn nguồn gốc untracked đã liệt kê; thay đổi FE của phiên đã lưu patch riêng. Không push và không commit secret.

## Tiếp tục Phase 1 — Docker runtime thực

- Đã kiểm tra đủ 5 commit cũ. Docker Engine 29.9.3 truy cập được sau escalation, không còn blocker daemon cũ.
- Project riêng datn-qa, volumes riêng: PG17 :55433, MinIO :19000, API :18000, Nginx :13000, Mailpit :18025. Secret ngẫu nhiên trong tests/.runtime/qa.env (ignored), không dùng .env SMTP hoặc DB host :5432.
- Sửa lỗi Docker thực: image MinIO Docker Hub/Quay từ chối tải nên build source official ghim release; script container thiếu PYTHONPATH; web health localhost gặp IPv6; catalog NOT NULL PG18 khác PG17.
- Canonical manifest bỏ NOT NULL trùng trong pg_constraint PG18; vẫn kiểm attnotnull mọi cột. Giữ CHECK/FK/UNIQUE/exclusion/triggers và byte DA.sql, không stamp mù/nới schema.
- Build/up thành công; migrate/storage-init exit 0; db/minio/api/web/mailpit healthy. 12 test baseline PASS trên cả PG17/PG18 (fresh/adopt/repeat/drift).
- check_qa_stack.py PASS: readiness HTTP thực, SPA fallback, proxy401, DB/object checksum giữ qua restart, bucket private, SMTP app → Mailpit. Marker QA đã dọn; 56 bảng ngoài roles rỗng, roles 8.
- Chưa có scanner/files workflow, backup/restore hoặc nghiệm thu production. Tiếp tục Phase 2 bulk account import/UI rồi các phase còn thiếu.

## Phase 2C — bulk tài khoản sinh viên từ nguồn chính thức

- Commit hạ tầng đã chốt: `dfb25c5`. Không làm lại baseline/auth/học vụ trước đó.
- API mới: POST /api/v1/academic/student-accounts/import (JSON), POST /import-file (CSV/XLSX bytes), POST /{user_id}/send-invite. TRAINING theo khoa/lớp, không ADMIN bypass hoặc nhập role từ file.
- File có header student_code,full_name,email,username; class_id chọn từ catalog thật; source_verified=true và reason bắt buộc. Tối đa 500 hồ sơ/2 MB, cùng bảo vệ XLSX/formula/ZIP của parser đã có.
- Preview lỗi theo dòng, không ghi/gửi thư. Token ký gắn actor/authz/payload/state; commit khóa đối chiếu lại, atomic. Trùng email/username/mã SV hoặc khác hồ sơ/scope không được merge/bịa/thay dữ liệu. Import lại đúng identity giữ nguyên user/status, không mở khóa hay grant thêm role.
- Chỉ tạo users INVITED/password NULL + student_profiles + STUDENT scoped faculty + settings + audit/approval. Không eligibility/enrollment và không mật khẩu mặc định. **Commit import không gửi thư** (invitations_sent=0); gửi là thao tác riêng qua SMTP thật, chỉ báo sent sau commit/gửi được xác nhận. Lỗi gửi giữ tài khoản INVITED, không báo thành công giả.
- Giữ trang TrainingImport/CSS/layout, thêm lựa chọn loại danh sách và panel dùng component hiện có; preview/commit/upload bytes thật, lỗi/loading rõ; gửi lời mời riêng có số lượng SMTP đã xác nhận. File gốc untracked chỉ lưu patch `docs/changes/phase2c-frontend.patch`; component/adapter mới là file riêng của phiên.
- Test: **56 pytest PASS PG18** (21.14s), **56 PASS PG17 Docker** (21.92s), **8 test TS PASS**, lint/build/Ruff PASS. Edge auth + ghi danh + bulk account smoke PASS, gồm lỗi email, xác nhận nguồn, file bytes, preview/commit, chưa tự gửi email, explicit SMTP thật. PostgreSQL đối chiếu user INVITED/password NULL/mã 00077, không enrollment thừa; fixture rollback.
- Coverage hiện tại **33/95** call FE khai báo trong OpenAPI, 62 còn thiếu (không phải nghiệm thu V1). Staff bulk/UI CRUD/role-scope/pagination và Phase3–8 chưa hoàn chỉnh.

## Phase 2D — admin paging/search/sort/filter thực

- GET /api/v1/admin/users hỗ trợ page/page_size/search/status/sort; tìm tên/email/username/role còn hiệu lực. GET /admin/audit-logs hỗ trợ page/page_size/search/entity/action/sort, JOIN tên người thực hiện. COUNT cùng filter với SELECT; sort allowlist + UUID tie-breaker + NULLS LAST.
- Từ khóa %/_/backslash là literal; sort/status sai 422, TRAINING/STUDENT không được đọc admin. Không query identifier từ input raw.
- DataTable thêm chế độ server tùy chọn: không lọc/sort/phân trang lại tập con, tổng từ meta; search/sort/filter reset trang, giữ loading/error/empty trung thực, clamp trang khi total giảm. Các bảng local cũ giữ chế độ local.
- AdminUsers/AdminAudit nhận envelope meta và query key đầy đủ; status filter, errors thật, chặn nút invite/unlock ở trạng thái sai. CSV client ghi rõ “Xuất trang hiện tại” và tên file có số trang; export toàn bộ vẫn TODO Phase7.
- Patch nguồn gốc: docs/changes/phase2d-frontend.patch + SHA baseline. Hook mới use-server-table.ts thuộc phiên; index.css/AppShell/router SHA không đổi. Build CSS asset có thay đổi nhỏ do extractor; không thay CSS source/layout/UI kit.
- **60 pytest PASS PG18** (23.29s), **60 PASS PG17 Docker** (25.90s), 8 TS trước đó PASS, lint/build/Ruff PASS. 4 test paging mới: hơn 25 records, total/filter/role expiry, literal search, sort injection rejected, audit actor/filter, 403.
- `run_qa_tests.py --browser` PASS Edge/Vite/API host→PG17 Docker: regression auth/ghi danh/bulk SV + 35 user tổng, trang2 không trùng/trang đủ10, sort/filter/search server, reset trang, audit pages/search/sort và CSV đúng trang. Fixture rollback toàn bộ, không cấp account runtime.
- Tiếp theo: Phase2 UI danh mục/eligibility/role-scope/concurrency còn thiếu; sau đó Phase3 file/scanner và Phase4–8. Chưa nghiệm thu toàn V1.

## Chốt trạng thái phiên tiếp tục

- Commit mới đã có: `dfb25c5` (Docker runtime/PG17), `0c7ee78` (bulk tài khoản SV). Phân trang quản trị được chốt trong commit chức năng Phase2D kế tiếp; tra `git log --oneline` để lấy SHA.
- QA đã rebuild bản mới và chạy lại `check_qa_stack.py`: PASS readiness, proxy, private storage, restart/persistence, SMTP; đã dọn marker và xác nhận 56 bảng ngoài roles rỗng, roles đúng 8 dòng. PG18 cũng đã kiểm tra schema/count sau regression, không còn fixture.
- Project `datn-qa` đã stop an toàn, giữ nguyên volumes và env QA ignored; cluster test PG18 :55432 đã dừng. Không thay đổi PostgreSQL host :5432. Khi tiếp tục, khởi động đúng stack/cluster test theo operations, không tạo lại secret hoặc xóa volume.
- Không push, không commit `.env` hay nguyên file nguồn gốc untracked. Frontend đã sửa trực tiếp; patch Phase2/2B/2C/2D và baseline lưu các thay đổi để đối chiếu/khôi phục theo thứ tự, không chạy lại script kết nối cũ trên source đã sửa.

## Phase 2E — điều kiện tham gia và xét duyệt trên UI

- Đã kiểm tra commit gần nhất `9951b3d`, không làm lại các lát cắt cũ. `frontend/package-lock.json` có thay đổi từ trước phiên: giữ nguyên, không stage/commit.
- POST /api/v1/academic/eligibility/import-file nhận CSV UTF-8/XLSX bytes có header student_code,status,reason; tối đa 500 dòng/2 MB, không công thức/macro/external links; nhập PENDING/APPROVED/REJECTED, OVERRIDDEN chỉ qua review riêng có lý do. Dùng cùng preview token/payload/state/actor, commit atomic của API JSON; không tạo user hay enrollment.
- GET /academic/eligibility thêm page/page_size/search/status/sort + meta COUNT, JOIN người duyệt; scope offering từ DB. Phần list trước đây trả mọi dòng nay phân trang mặc định 25, frontend mới lấy trang server; không có consumer cũ phụ thuộc tải toàn bộ.
- Sửa lỗi preview lộ tên/lớp/ID/quyết định sinh viên khác khoa; import ghi approval_events từng quyết định; preview chặn việc rút điều kiện của enrollment ACTIVE; review kiểm đợt OPEN/ACTIVE và ghi audit, expected_status chặn ghi đè quyết định cũ.
- Trang import thêm lựa chọn điều kiện, panel dùng UI kit/DataTable/ApprovalModal hiện có, file bytes/preview lỗi/lưu/xét duyệt/filter/paging thật; đổi dữ liệu hoặc offering hủy preview cũ. Giữ routes/layout/CSS. Source gốc lưu bằng phase2e patch + SHA, component mới thuộc phiên.
- **65 pytest PASS PG18** (24.79s), **65 PASS PG17 Docker** (26.54s), 8 TS PASS, lint/build/Ruff PASS. Lần regression trung gian có 5 lỗi setup fixture sau auto-fix Ruff xóa import; đã sửa cách đăng ký fixture, không bỏ test. E2E Edge PG17 PASS toàn bộ auth/bulk/admin và luồng học vụ: tạo đợt/policy → preview eligibility lỗi → upload CSV thật → PENDING → OVERRIDDEN qua modal có reason → ghi danh ACTIVE. Fixture rollback.
- Giới hạn: chưa E2E upload XLSX qua browser (API XLSX đã PASS), chưa test concurrency nhiều connection, chưa UI CRUD danh mục/hồ sơ hoặc quản lý role/scope đầy đủ. Phase2 và toàn V1 vẫn chưa nghiệm thu.

## Phase 2F — tạo/xem danh mục học vụ từ giao diện

- Phase2E đã commit `63721d3`. Nút Danh mục học vụ trong trang Đợt học phần mở panel dùng Card/Input/Select/DataTable hiện có; không thêm route/sidebar hoặc sửa CSS/layout.
- Khoa → chương trình → lớp → học kỳ tạo qua 4 API POST đã có; typed adapter mới, chọn quan hệ từ catalog thật, validate required/độ dài/ngày, hiển thị lỗi server và giữ form khi thất bại. Thành công chỉ sau API commit; invalidate catalog/offering để form ghi danh/bulk/policy nhận ID thật.
- UI chỉ cho quyền TRAINING toàn trường tạo khoa/học kỳ; chương trình/lớp lấy faculty scope còn hiệu lực từ /me, không coi grant riêng offering là quyền tạo danh mục khoa. Backend tiếp tục là nơi quyết định quyền; không ADMIN bypass.
- E2E mới bắt đầu khi cả 4 bảng danh mục rỗng, tạo bằng browser, thử mã khoa trùng nhận 409 và form còn nguyên, reload đọc lại DB. Runner đã bỏ seed danh mục; Python kiểm mỗi bảng đúng 1 dòng rồi dùng chính các ID đó cho academic/bulk/admin regression. Toàn fixture rollback. Typecheck/build/Ruff PASS; CSS asset hash không đổi. Sửa lỗi TS inference ban đầu và accessible label của trường bắt buộc trước khi PASS.
- Chỉ phần tạo/xem đã hoàn thành; chưa sửa/xóa danh mục hoặc UI hồ sơ. Không coi Phase2 DONE. Coverage tĩnh hiện 40/102 call FE có path/method backend, 62 thiếu; không phải tỷ lệ nghiệm thu.
- Docker build trực tiếp FAIL vì lockfile người dùng có sẵn thiếu package native/optional Linux. SHA Git của file giữ nguyên `617d783363c23b199434846f23da7cb498d0978f`; không stage/ghi đè. Script prepare_frontend_qa_context.py tạo context ignored dùng lock HEAD sau kiểm dependency/version/source/integrity giữ nguyên, không nâng version. Build/up bằng QA override đã PASS, migrate/storage-init exit0, stack healthy; check_qa_stack.py PASS readiness/proxy/private bucket/restart DB+object/SMTP và dọn marker. Cần sửa đồng bộ working-tree lock trước build/deploy trực tiếp; không gọi lần build lỗi là PASS.
- Cuối phiên kiểm PG18 schema/count PASS: 56 bảng ngoài roles rỗng, roles 8; QA PG17 cũng sạch sau kiểm runtime. Trạng thái stop stack/cluster và commit tiếp tục ghi bên dưới.

## Bàn giao sau Phase2E/2F

- Commit Phase2E: `63721d3`. Phase2F được commit kế tiếp với tiêu đề “tạo danh mục khoa chương trình lớp và học kỳ trên giao diện”; lấy SHA bằng git log. Không viết lại các luồng đã PASS.
- Đã stop toàn bộ project datn-qa (services exit0) và cluster test PG18 :55432; giữ volumes/data, không tác động host :5432. Env QA vẫn ignored; không push/commit secret.
- Bước kế tiếp Phase2: sửa/xóa danh mục có kiểm tra tham chiếu và lưu quyết định, UI hồ sơ SV/cán bộ, quản lý role/scope/thời hạn và invitation UI, kiểm concurrency + auth forms + browser XLSX. Sau đó Phase3 files/scanner, Phase4–8. Chưa nghiệm thu V1.
- Khi kiểm Docker lại: đọc G31 và operations, lock working tree còn lỗi optional packages, dùng QA context đã kiểm chứng nếu cần giữ nguyên thay đổi người dùng; đừng gọi npm install trong Docker để lách lock. Baseline patch frontend áp dụng nối tiếp 2/2b/2c/2d/2e/2f, không chạy lại script kết nối cũ lên source đã sửa.

## Phase 2G — sửa/xóa danh mục có quyết định và chống ghi đè

- Tiếp tục từ `c7efd5f`. Bổ sung PATCH /academic/{faculties,programs,classes,terms}/{id} và DELETE /academic/catalog/{kind}/{id}. Request bắt buộc reason và expected_revision SHA256 snapshot catalog; kiểm lại actor/session/quyền, khóa bản ghi FOR UPDATE. Không sửa DDL.
- Khoa/học kỳ cần TRAINING toàn trường; chương trình/lớp cần quyền khoa, không nhận quyền từ grant riêng offering. Không ADMIN bypass. Parent faculty/program không nằm trong DTO edit; học kỳ đã có đợt không cho sửa. Xóa chỉ khi FK gốc cho phép, không CASCADE/nới schema. Audit before/after và approval reason lưu cùng transaction, giữ lịch sử sau xóa.
- UI dùng form hiện có + ApprovalModal cho sửa/xóa có lý do, hủy sửa, lỗi 409/422 thật, invalidate catalog/offering sau commit; khóa chọn parent khi sửa. Không đổi routes/layout/CSS.
- **72 pytest PASS PG18** (31.71s), **72 PASS PG17 Docker** (34.36s), 8 TS PASS, lint/build/Ruff PASS. 7 test mới: CRUD 4 danh mục; stale sửa/xóa; reason; FK giữ hồ sơ; học kỳ đang dùng; RBAC/parent; 2 kết nối thật với 2 actor tranh revision, đúng 1 commit + 1 STALE_CATALOG và 1 audit. Edge E2E PG17 PASS sửa tên có reason/xóa khoa tạm/xóa khoa đang dùng bị409, cùng regression auth/academic/bulk/admin. Coverage 45/107 declared, 62 thiếu, không phải nghiệm thu.
- Lần thử concurrency đầu sai fixture ACTIVE thiếu password; sau khi sửa, cleanup history bị trigger append-only chặn. Đã giữ trigger/lịch sử, disable actor/revoke session và đổi tên riêng DB test PG18 cũ thành datn_catalog_concurrency; tạo datn_tests mới rỗng, không DROP/TRUNCATE/import chồng. Test nay dùng datn_catalog_concurrency riêng trên PG17/PG18, giữ audit evidence và luôn disable actor/revoke session/remove role sau test. Không gọi DB concurrency là rỗng; DB test chính dùng rollback fixture.
- Bước tiếp theo thay cho mục bàn giao cũ: UI hồ sơ SV/cán bộ, role/scope/thời hạn, invitation UI, concurrency auth/import, browser XLSX và Phase3–8. Chưa nghiệm thu V1. Lock người dùng giữ nguyên, QA dùng context riêng theo G31.
- Đóng gói API/web với QA context lock chuẩn build PASS. Lệnh up/check_qa_stack đầu bị automatic approval review chặn trước thực thi do usage limit; sau khi user tiếp tục, xét duyệt hoạt động lại. Đã up/check_qa_stack PASS bản 2G: readiness/SPA/proxy/private S3/restart persistence/SMTP và cleanup marker. Đây là kết quả chạy mới, không dùng lại probe cũ.
- Phase2G đã commit `da62911`. Không làm lại mã. Không stage frontend/package-lock.json (thay đổi trước phiên, SHA Git 617d783363c23b199434846f23da7cb498d0978f) hoặc nguồn gốc untracked.

## Phase 2H — danh sách hồ sơ SV, đính chính tên và lời mời sau reload

- GET /api/v1/academic/students phân trang/count/search/sort server, filter class_id/account_status; JOIN hồ sơ/lớp/khoa/username/email thật. TRAINING toàn trường/khoa, không cấp quyền danh tính từ grant riêng offering; ADMIN/STUDENT không bypass. Không trả password/token/hash phiên.
- PATCH /academic/students/{user_id} chỉ nhận full_name/expected_revision/reason; trim tên/lý do, lock theo thứ tự chung account import/invite rồi actor/session/profile. Stale409, scope404, parent/email/student_code/status không thuộc DTO422. Approval/audit trước/sau cùng commit; không tạo enrollment/eligibility/role hoặc đổi mật khẩu/email.
- UI trong trang import chọn Hồ sơ và lời mời sinh viên, DataTable server/search/filter, chọn đính chính và modal reason. Mã SV giữ 0 đầu. Có gửi lại lời mời INVITED từ danh sách đã lưu sau reload, SMTP endpoint thật; lỗi/sent theo kết quả server. Bulk import invalidate danh sách hồ sơ. Không thêm route/sidebar/CSS; file gốc lưu patch phase2h + baseline SHA.
- **75 pytest PASS PG18** (42.67s), **75 PASS PG17** (35.53s). Ba test mới kiểm 28 records/paging/count/filter/search literal/allowlist, không auth secrets, name correction/audit/identity unchanged/stale, reason/blank422, scope khoa/offering/ADMIN/STUDENT. Edge PG17 PASS auth/catalog/academic/bulk/profile/admin; đính chính tên → reload đọc DB → gửi lại invite, SMTP receiver xác nhận tổng 2 thư. Fixture rollback DB chính.
- Lint/build/Ruff PASS; 8 TS PASS trong cùng phiên (không thay business-rules sau lần chạy). Linux API/web build QA context PASS, CSS asset giữ index-DcZYCec2.css. Coverage 47/109 declared, 62 thiếu, không phải nghiệm thu V1. Còn warning bundle >500kB/Starlette-httpx.
- Tiếp tục hồ sơ cán bộ + validity/scope khi tạo staff, role/scope/thời hạn/invitation, chuyển lớp/khoa có đồng bộ lịch sử, concurrency auth/import, browser XLSX và Phase3–8. Chưa nghiệm thu toàn Phase2/V1.
- Bản 2H đã up và check_qa_stack mới PASS readiness/SPA/proxy/private storage/restart DB+object/SMTP, marker đã dọn. Check PG18 schema/56 bảng ngoài roles rỗng/roles8 PASS; PG17 DB chính sạch trong probe. Verify hai DB concurrency PASS: audit được giữ, mọi actor DISABLED/session revoked/role grants0.
- Cuối phiên đã stop datn-qa (services exit0) và riêng PG18 test cluster :55432, giữ data/volumes; host :5432 không bị sửa/dừng. Commit 2G `da62911`; phần 2H chốt commit tiếp theo với tiêu đề tra cứu hồ sơ sinh viên/đính chính tên/lời mời. Không viết lại phần đã PASS; không chạy script kết nối frontend cũ hoặc ghi đè baseline SHA.

## Phase 2I — hồ sơ cán bộ và kiểm quyền còn hiệu lực

- Tiếp tục từ `6148a99`, giữ nguyên thay đổi lockfile có sẵn (SHA Git 617d783363c23b199434846f23da7cb498d0978f). Không sửa DDL/seed/role grant từ thao tác hồ sơ.
- POST /academic/staff đã sửa lỗi chấp nhận role hết hạn/chưa hiệu lực hoặc role offering thuộc khoa khác. Candidate phải là user INVITED/ACTIVE, có TRAINING/FACULTY/ADVISOR/REVIEWER/PANEL còn hiệu lực đúng khoa; role offering phải JOIN khoa offering. Kiểm lại dưới khóa trước INSERT, không chỉ dựa danh sách UI.
- GET /academic/staff/candidates có page/count/search; GET /academic/staff có page/count/search/sort/faculty filter. Chỉ TRAINING khoa/toàn trường quản lý danh tính, không ADMIN bypass hoặc grant riêng offering. Candidate đã có profile không hiện lại, duplicate DB409. Read không trả auth secrets.
- POST tạo hồ sơ nay **bắt buộc reason** (đổi contract có chủ đích), trim mã/tên/lý do và ghi approval/audit. PATCH /academic/staff/{user_id} sửa full_name/title/expertise/max_supervisions với reason/expected_revision, lock/revalidate/stale409 và audit before/after; không đổi mã cán bộ/khoa/account/role. NULL giới hạn là chưa xác định, 0 giữ nguyên0, integer theo miền vật lý SQL.
- Trang import thêm Hồ sơ cán bộ: chọn khoa và tài khoản thực đã cấp quyền qua API candidates có paging/search, nhập thông tin chính thức, modal reason, xem/sửa/lưu/reload. Giữ UI kit/routes/sidebar/CSS; source gốc lưu patch phase2i + SHA. Không tạo account hoặc gửi email từ tạo profile; tài khoản INVITED vẫn phải kích hoạt bằng luồng invite có sẵn.
- **84 pytest PASS PG18** (48.97s), **84 PASS PG17** (62.29s), thêm9ca cho 27 candidates/profiles/paging, validity/faculty/offering, INVITED/disabled/student-only, stale candidate/revision, validation/reason/immutable parent và audit/roles unchanged. **8 TS PASS**, lint/build/Ruff PASS. **7 Edge smoke PG17 PASS**, gồm account thật → profile mã000GV → sửa chuyên môn/giới hạn0 → reload và kiểm DB; SMTP vẫn2thư từ luồng SV, không email phát sinh từ profile.
- E2E trung gian FAIL do thiếu option STAFF và test reload rồi goto ngay làm hủy refresh. Đã sửa option và thực hiện đúng một reload chờ auth khôi phục; không nới refresh reuse detection. Chỉ lần cuối được báo PASS. Concurrency auth/navigation gián đoạn vẫn thuộc việc chưa nghiệm thu.
- Docker API/web Linux build bằng QA context lock chuẩn PASS; CSS asset index-DcZYCec2.css không đổi. Coverage 51/113 declared, 62 thiếu, không phải tỷ lệ nghiệm thu. Còn bundle >500kB/Starlette warning và build trực tiếp lock working tree chưa đạt như G31.
- Tiếp theo: quản lý cấp/thu hồi role, scope và thời hạn, UI mời tài khoản quản trị/cán bộ; chuyển lớp/khoa có đồng bộ history; bulk staff nếu cần đối chiếu V1; concurrency auth/import và browser XLSX; Phase3 files/scanner rồi Phase4–8. Chưa nghiệm thu Phase2 hoặc toàn V1.
- Probe mới bản 2I PASS readiness/SPA/proxy/private S3/DB+object restart persistence/SMTP Mailpit và cleanup marker. Datn_tests PG18 schema/56 bảng rỗng/roles8 PASS; PG17 main sạch trong probe. Cả hai DB concurrency vẫn giữ audit, mọi actor DISABLED/session revoked/role grants0.
- Đã stop datn-qa (services exit0) và riêng cluster test PG18 :55432, giữ data/volumes; không đụng host :5432. Code 2I chốt commit với tiêu đề quản lý hồ sơ cán bộ/kiểm tra vai trò còn hiệu lực, lấy SHA bằng git log. Không làm lại 2H `6148a99` hoặc 2I đã PASS; không stage lock người dùng hay nguyên file gốc untracked. Khi tiếp tục khởi động đúng test stack/cluster theo operations, dùng QA context G31 nếu chưa sửa working-tree lock.

## Phase 2J — phân quyền theo phạm vi/thời hạn và mời tài khoản quản trị

- Tiếp tục từ `8efea88`. API mới GET /admin/role-catalog; GET/POST /admin/users/{user_id}/roles; PATCH/DELETE /admin/users/{user_id}/roles/{assignment_id}. GET trả toàn bộ gán quyền gồm ACTIVE/SCHEDULED/EXPIRED, labels JOIN và revision snapshot; chỉ ADMIN toàn hệ thống, không coi ADMIN legacy có faculty/offering scope là quyền toàn cục.
- Mutation bắt buộc reason/expected_revision, kiểm lại actor/session sau advisory lock chung account, khóa target user, chống stale409 và scope/ID sai. Cấm tự sửa role của admin đang thao tác, kiểm còn ít nhất một ADMIN ACTIVE tại lúc commit; quyền ENTERPRISE phải qua quy trình liên kết DN. Scope offering phải đúng khoa và được chuẩn hóa về khoa offering. STUDENT chỉ cấp cho hồ sơ chính thức đúng khoa; generic invitation không nhận STUDENT hoặc ENTERPRISE.
- Ghi approval/audit before/after trong cùng transaction, tăng authz_version và revoke toàn bộ session target ngay; tạo notifications thật. Thu hồi xóa gán quyền mutable nhưng giữ lịch sử append-only; không xóa profile/enrollment hoặc sửa schema. Đổi thời hạn giữ code/scope cố định, yêu cầu gửi cả valid_from/valid_to (nullable, timezone-aware, end>start).
- POST /admin/users/invite hỗ trợ thời hạn, validate mọi scope/normalize/dedupe trước tạo user, reason trim, lưu audit/approval từng quyền. User INVITED/password NULL, chỉ có hiệu lực theo lịch và cần email activation thật; không tạo profile mẫu. UI mời một vai trò ban đầu, thêm các vai trò khác qua quản lý quyền. ADMIN không tự grant business role cho mình; admin khác thực hiện khi cần.
- UI giữ AdminUsers/DataTable/ApprovalModal, thêm Mời tài khoản mới và Quản lý quyền; chọn role/khoa/offering từ DB, thời gian địa phương → ISO aware, summary scope/time cụ thể, source confirmation, loading/error và lịch quyền thật. Form giữ revision khi bắt đầu sửa, refetch/poll không thay snapshot đang quyết định. Không thêm route/sidebar/CSS. Source gốc lưu patch phase2j + SHA, components/types mới thuộc phiên.
- **90 pytest PASS PG18** (53.25s), **90 PASS PG17** (75.50s), thêm6ca cho session revoke/JWT cũ401/authz bump/notifications/audit, date/states/duplicate/stale/cross-user ID, self/enterprise/ADMIN scope, invitation SMTP/official student và 2 admin với 2 connection thật chỉ1commit/1stale. Race chạy DB concurrency riêng và cleanup disable/revoke/roles0, giữ audit.
- **9 Edge smoke PG17 PASS**: các luồng cũ + invite nguồn chính thức → cấp ADVISOR đúng offering → API decision thật xen lúc form mở/refetch → UI stale409 → đổi lịch SCHEDULED → revoke; SMTP tổng3thư. Kích hoạt token SMTP qua API thật, user mới login TRAINING đúng khoa, nhận/đọc4 notifications thật. Fixture DB chính rollback. 8 TS/lint/build/Ruff PASS; Docker Linux build QA context PASS; CSS hash giữ nguyên.
- Coverage 57/119 declared, 62 thiếu; không phải nghiệm thu V1. Lần test đầu dùng email .invalid bị EmailStr chặn, đã đổi fixture sang example.org + SMTP receiver cục bộ, không nới validation. Còn warning bundle/Starlette và lock working tree thiếu optional Linux (giữ nguyên SHA 617d783363c23b199434846f23da7cb498d0978f).
- Tiếp theo: rà acceptance Phase2 còn thiếu (chuyển lớp/khoa, bulk staff nếu V1 bắt buộc, auth forms/multi-tab/rapid reload và thời hạn ADMIN), rồi Phase3 file bytes/MinIO/quarantine/scanner/download ACL; Phase4–8 vẫn bắt buộc. Chưa nghiệm thu toàn V1.
- Probe bản 2J PASS readiness/SPA/proxy/private S3/DB+object restart persistence/SMTP Mailpit và cleanup marker. Main datn_tests PG18 schema/56 bảng rỗng/roles8 PASS; PG17 main sạch trong probe. Hai DB concurrency giữ audit, mọi actor DISABLED/session revoked/role grants0. Không gọi DB concurrency là rỗng.
- Cuối phiên đã stop datn-qa (services exit0) và riêng PG18 test cluster :55432, giữ data/volumes, không thay host :5432. Chốt 2J bằng commit cấp/thu hồi quyền theo phạm vi/thời hạn và mời tài khoản, lấy SHA bằng git log. Không làm lại 2I `8efea88` hoặc 2J đã PASS. Patch gốc frontend nối tiếp 2/2b/2c/2d/2e/2f/2h/2i/2j; không apply lại lên source đang sửa, không ghi đè baseline hoặc lock người dùng.

## Phase 3A — upload bytes, scanner thật, tải theo chủ sở hữu và phiên bản CV

- Tiếp tục từ `5d8c6bd`, không làm lại2J. Tạo module files: multipart upload thật, parser PDF/DOCX/image/ZIP + MIME/size/extension/SHA256; bytes private MinIO, trạng thái QUARANTINED/SCANNING/READY/BLOCKED/FAILED thực. ClamAV1.5.4 pinned digest, daily signatures≤72 giờ, INSTREAM, không fallback giả khi mất scanner. Compose volume chữ ký/health/giới hạn quét/AlertEncrypted/AlertExceedsMax, API chờ scanner healthy; QA3310 chỉ publish loopback13310. Không thay DA.sql hoặc nới trigger READY.
- API hoạt động: POST /files/upload; GET /files phân trang; GET /files/{id}; POST /files/{id}/scan; GET /files/{id}/download; GET /files/{id}/content bằng ticket60 giây bind owner/session/authz/file/hash. Chỉ owner, ADMIN không bypass; file khác404, unready409, phiên revoke/ticket sai401; object mất/sai checksum503+FAILED. Không trả object_key. Audit upload/scan/integrity/CV thật. Chi tiết contract và giới hạn ở [phase3-files.md](phase3-files.md).
- GET/POST /student-cvs cho STUDENT có profile chính thức. Chỉ file_id READY PDF/DOCX≤10MiB chính chủ; profile lock cấp version, retry cùng file không tạo bản trùng; tên/size/MIME lấyDB. Không thêm is_default. Trang CV/dropzone/preview giữ giao diện, gửi bytes và chờ scan; FAILED retry, lỗi thật; xem/tải đúng bytes server thay tài liệu text giả. Các callers FilePreview chưa có file_id bị khóa tới khi nối nghiệp vụ tương ứng. Source gốc lưu patch phase3a + baseline SHA, modulefiles mới track trực tiếp; không apply lại patch lên tree đã sửa.
- **109 pytest PASS PG17 (65.74s),109 PG18 (58.77s)**, thêm19ca; **10 Edge smoke PASS** gồm CV activation SMTP→upload→READY→version→reload→download so bytes→preview. 8TS/lint/build/Ruff PASS. Docker Linux build QA context PASS, scan PDF thực từ Linux API trước/sau restart PASS; probe readiness/SPA/proxy/private S3/persistence/SMTP và ticket không vào log PASS. CSS asset không đổi. PG17/18 main56 bảng rỗng/roles8; bucket test không còn object; concurrency DB giữ audit và actors disabled/sessions revoked/roles0.
- Lỗi thử trung gian là fixture phiên logout/username/pypdf7 API, đã sửa và chạy full109 ở mã cuối; không nới kiểm tra. Còn cảnh báo bundle/Starlette. Lock người dùng giữ nguyên Git hash617d783363c23b199434846f23da7cb498d0978f; build Linux qua contextQA như G31, không commit lock hay nguồn gốc untracked/.env. Coverage62/121 declared,59thiếu; không phải nghiệm thu V1.
- **Tiếp theo**: Phase3B rà các form external evidence/đề tài DOCX/báo cáo/phiếu/biên bản để chỉ dùng file_id; mở ACL theo entity nghiệp vụ thật trong Phase4–7, DN chỉ CV ứng tuyển của DN còn quyền, GVHD/hội đồng theo phân công. Bổ sung race scan/retry/CV connection độc lập, outage/chữ ký cũ/giới hạn scanner/browser DOCX+file lớn, retention/quota/cleanup/backup. Phase2 còn các mục acceptance đã nêu (chuyển lớp/khoa, authforms/concurrency/bulkstaff nếu bắt buộc); Phase4–8 chưa hoàn tất. Không kết luận hoàn chỉnh V1.
- Lệnh tiếp tục: khởi động đúng PG18 test bằng scripts/start_test_postgres.py, Docker datn-qa db/minio/clamav/mailpit; suite scripts/run_qa_tests.py, browser --browser. Cần đủ RAM cho ClamAV và mạng freshclam. Khi build web dùng prepare_frontend_qa_context.py nếu lock chưa sửa, thêm override QA. Xem operations và phase3-files trước khi chạy. Commit3A bằng tiêu đề upload/quét/tải file và CV thật, lấy SHA qua git log; không tạo lại module đã có.
- Cuối phiên đã dừng toàn bộ services của project datn-qa và riêng cluster PG18 test55432; giữ nguyên volumes/dữ liệu, không tác động host5432. Không push. Bước tiếp theo bắt đầu từ Phase3B ở trên, không chạy lại2J/3A hoặc script kết nối frontend cũ.

## Phase 3B — giấy tiếp nhận file_id và thẩm định doanh nghiệp tự tìm

- Tiếp tục từ `b8c21fa`, không làm lại3A. Module internships triển khai GET /external-company-requests/enrollments; GET /external-company-requests phân trang/count/search theo student/faculty; POST hồ sơ thật; PATCH /{id}/review. Server lấy student từ phiên, bắt buộc enrollment ACTIVE/eligibility APPROVED hoặc OVERRIDDEN, offering OPEN/ACTIVE, ngày trong đợt theo lịch Việt Nam, evidence file_id chính chủ READY PDF/DOCX/PNG/JPEG≤15MiB. Không fallback tên file hay student_id do client gửi.
- Lưu enterprise thật từ form, tax code có mutex/reuse khi danh tính khớp, không ghi đè thông tin DN đã tồn tại. Consent strict true + version external-placement-v1; trường chưa có cột (work_mode/contact_position/notice/consent) lưu trong audit append-only đúng request, không tự thêm cột hoặc bịa giá trị. Khóa actor/session/enrollment, revision và reason bắt buộc; SUBMITTED→VERIFYING→APPROVED/CHANGES_REQUESTED/REJECTED. Chỉ APPROVED mới tạo EXTERNAL placement ACTIVE có faculty approval, cùng transaction audit/approval/notification; giữ nguyên FK/unique/trigger. Không tạo account/member/partnership DN.
- Hồ sơ CHANGES_REQUESTED được bổ sung bằng hồ sơ mới có replaces_request_id; chuyển cũ WITHDRAWN và tạo mới atomically, giữ file/decision/audit/consent cũ. REJECTED có thể gửi đề nghị mới, không xóa lịch sử. Đã có placement thì chặn gửi trùng, chuyển nơi dành cho workflow sau.
- File ACL mở thêm đúng giấy tiếp nhận gắn external request cho FACULTY còn hiệu lực đúng khoa/offering; kiểm lại khi cấp ticket và đọc content. Không mở mọi file của SV, không scan file người khác hoặc ADMIN/TRAINING/DN bypass. Hai UI giữ routes/layout/CSS: chọn enrollment thật, upload file_id, consent, list/error/paging/reload/bổ sung; Khoa xem/tải thật, bắt đầu xác minh và reason cho từng quyết định. Snapshot revision không tự nâng khi refetch. Source gốc lưu patch/baseline phase3b, type mới track riêng.
- **125 pytest PASS PG17 (91.13s),125 PASS PG18 (77.11s)**, thêm16ca nghiệp vụ; **11 Edge smoke PASS** gồm10 regression và student→Khoa nộp/tải exact bytes/xác minh/duyệt/placement DB/no DN account. SMTP vẫn3 thư, enrollment của SV qua API eligibility/import thật; actor Khoa là fixture test riêng, không seed runtime. 8TS/lint/build/Ruff PASS; Docker Linux API/web build QA context PASS, CSS index-DcZYCec2.css giữ nguyên.
- Lỗi thử trung gian: fixture chia sẻ Session có đọc ngoài mutex, selector modal trỏ nhầm drawer, fixture biên ngày rút end_at sớm hơn enrollment_deadline bị CHECK SQL chặn. Đã sửa fixture/selector, giữ nguyên CHECK/nghiệp vụ và chạy lại suite cuối. Teardown cũ truy vấn DB đang abort để tìm object nên bỏ sót2 PDF fixture; đã xác minh timestamp/size/SHA và dọn đúng2key, sửa spy ghi nhận actual storage writes để dọn kể cả DB lỗi. Bucket test cuối rỗng; main PG18 sạch56 bảng/roles8, concurrency DB giữ audit/actors disabled/sessions revoked/roles0.
- Coverage66/122 declared,56 thiếu, không phải nghiệm thu V1. Còn cảnh báo bundle/Starlette và lock Linux optional G31; hash lock người dùng vẫn617d783363c23b199434846f23da7cb498d0978f, không stage. Xem [phase3b-external.md](phase3b-external.md), test-results và ma trận acceptance; UC11/12 vẫn IN_PROGRESS do chưa đầy đủ concurrency/acceptance TT.
- **Bước tiếp theo**: tiếp tục Phase3 file_id đề tài DOCX/báo cáo tuần/ĐATN/hồ sơ cuối kỳ/phiếu/biên bản, gắn ACL theo assignment/entity thật. Phase4 partnership/member/posting/apply/quota/transfer và hồ sơ/điểm TT vẫn thiếu; UI placements còn chưa có API tổng hợp, không dùng trạng thái duyệt để tuyên bố các luồng đó hoàn tất. Bổ sung race submit/review/replacement bằng connection độc lập và kiểm hết thời hạn thực tế, retention/quota/backup. Không kết luận Phase3/4 hoặc V1 hoàn chỉnh.
- Tiếp tục dùng scripts/run_qa_tests.py và --browser trên test stack riêng; log lỗi Node mới tests/.runtime/external-company-browser.log (ignored). Không chạy lại patch/connector cũ trên source hiện tại; không rewrite module đã đạt. Commit3B bằng tiêu đề hồ sơ DN tự tìm/xác minh/placement thật, tra SHA bằng git log; không push hoặc commit .env/lock/source gốc không liên quan.
- Probe Docker cuối3B PASS Linux scanner trước/sau restart, DB17 schema/56 bảng business-auth rỗng/roles8, readiness/SPA/proxy401/private S3/persistence/SMTP và ticket không xuất hiện trong log. Đã stop datn-qa và riêng cluster test PG18:55432, giữ volumes/data, không đổi host5432. Khi tiếp tục khởi động đúng QA theo operations, giữ trạng thái3A/3B đã đạt.

## Phase 3C — hồ sơ thực tập cuối kỳ EXTERNAL, phiên bản và đối chiếu Khoa

- Tiếp tục từ `6d7473b`, không làm lại3B. GET /internship-placements có page/count/search server, scope student/faculty; GET /{id}/submissions giữ lịch sử. POST /{id}/final-submission nhận expected_revision và file_id thật cho báo cáo/phiếu/minh chứng, URL HTTP/HTTPS không fetch; owner/enrollment/placement ACTIVE, offering OPEN/ACTIVE, deadline, định dạng/kích thước/READY được kiểm ở server. Báo cáo và phiếu riêng, ≥1 minh chứng; chỉ tạo version mới sau CHANGES_REQUESTED, không ghi đè bản cũ.
- Mỗi lần nộp tạo company_evaluations PENDING với score NULL; điểm tự khai nullable/kể cả0 chỉ ghi audit COMPANY_FORM_UPLOADED. Event INTERNSHIP_SUBMITTED liên kết đúng evaluation_id với từng version và previous_submission_id, không đoán phiếu theo created_at; không thêm cột vào DA.sql. Khóa actor/session/placement/enrollment/offering và files theo thứ tự ID, revision chống nộp theo snapshot cũ. Chưa mở submit PARTNER hoặc scope enterprise; không trả mock/empty thành công cho luồng chưa có quyền DN.
- PATCH /internship-submissions/{id}/verify: FACULTY đúng khoa/offering, latest SUBMITTED, reason+revision, kiểm lại tài liệu READY/chính chủ; VERIFIED hoặc CHANGES_REQUESTED cùng audit/approval/notification. Xác minh **hồ sơ** không xác minh **điểm DN**, không tạo internship_grades/final_grades hoặc COMPLETED placement. File ACL chỉ mở exact report/evidence/evaluation gắn submission cho Khoa đúng scope, còn kiểm lại khi đọc ticket; ADMIN/TRAINING/DN/GVHD/hội đồng không bypass.
- DTO SV không lộ official company_evaluation.score; TT chỉ lấy tt_score từ final_grades is_current/PUBLISHED, không lấy internship_grade APPROVED trước công bố. Điểm tự khai có trường/nhãn riêng. Khoa thấy approved TT thật nếu có, không prefill8.5. UI giữ routes/layout/CSS: chọn lượt học và paging thật, bỏ file-rep-mock/tên/size/link giả, 3file READY, loại từng minh chứng, giữ revision khi bắt đầu form, lịch sử v1/v2, FilePreview thật; Khoa reason cho cả xác minh/yêu cầu nộp lại. Nút xác minh phiếu/chấm TT chưa mở, không toast chốt điểm từ verify hồ sơ. Patch/baseline phase3c và type mới lưu riêng.
- **139 pytest PASS PG17 (107.26s),139 PASS PG18 (141.88s)**;14ca mới kiểm 3phần hồ sơ/atomic validation/owner/scope/expiry/late/stale/retry/history/điểm0/score NULL/chưa publish/paging27records. **12 Edge smoke PASS**, gồm11regression và v1→Khoa download exactbytes/yêu cầu nộp lại→v2→VERIFIED, v1+phiếu cũ còn đọc được, 2evaluation vẫnPENDING/score NULL,0grade/final_grade, SMTP vẫn3thư. Fixture rollback và dọn đúng keys. Không mock scanner/storage/API trong ca thành công.
- 8TS/lint/build/Ruff PASS; Docker Linux API/web build QA context PASS, CSS index-DcZYCec2.css không đổi. Coverage71/124 declared,53thiếu, không phải nghiệm thu V1. Giữ lock người dùng hash617d783363c23b199434846f23da7cb498d0978f; không stage/ghi đè `.env`/lock/source gốc không liên quan. Còn bundle>500kB/Starlette warning; scope enterprise và submit PARTNER bị từ chối có chủ đích đến khi có liên kết quyền thật.
- **Tiếp theo**: xác minh phiếu DN và nguồn điểm TT với reason/revision, phê duyệt điểm đúng điều kiện và giữ ẩn SV tới PUBLISHED; hoàn thiện PARTNER/member/posting/apply/quota/transfer. File_id đề tài/tuần ĐATN/bài cuối kỳ/biên bản và ACL assignment vẫn bắt buộc. Bổ sung race submission/review connection độc lập, deadline/policy/grade-lock/correction, quota/retention/backup. Không kết luận Phase3/4 hoặc V1 hoàn chỉnh. Chi tiết [phase3c-internship-submissions.md](phase3c-internship-submissions.md), test-results và TC12 IN_PROGRESS.
- Tiếp tục theo operations: khởi động đúng test stack PG17/MinIO/ClamAV/Mailpit và PG18test55432; scripts/run_qa_tests.py và --browser. Log Node mới tests/.runtime/internship-submission-browser.log (ignored), không commit PDF thật hoặc fixture. Không apply lại patch/connector cũ, không viết lại3A/3B/3C. Commit3C tiếng Việt hồ sơ cuối kỳ/phiên bản/đối chiếu, lấy SHA bằng git log; không push.
- Cuối lượt trước auto-review không thực thi lệnh kiểm tra/dừng QA do giới hạn sử dụng; chưa commit3C, không giả báo đã dừng. Ngày15/11 user tiếp tục, xét duyệt hoạt động lại: kiểm Ruff/diff, bucket test rỗng, PG18main/schema/56bảng rỗng/roles8 và audit concurrency vô hiệu actors PASS; probe3C mới PASS Linux scanner/restart/readiness/SPA/proxy/private S3/persistence/SMTP/log ticket. Chốt commit3C trước khi sửa nghiệp vụ tiếp theo; QA đang chạy để tiếp tục kiểm thử, không tác động host5432.

## Phase 4A — đối chiếu phiếu đánh giá DN EXTERNAL, chưa phê duyệt TT

- Đã chốt3C thành `bf56f3c`. Triển khai PATCH /company-evaluations/{id}/verify: FACULTY đúng khoa/offering, phiếu PENDING gắn đúng latest report VERIFIED, active placement/enrollment/offering. Bắt buộc reason, revision phiếu và revision report; VERIFIED cần Decimal0..10/≤2số lẻ và tên người đánh giá đã đối chiếu, không lấy điểm tự khai làm mặc định. Kiểm lại signed_file chính chủ READY/MIME/size. Ghi score/evaluator_name/verified_by/verified_at thật cùng approval/audit/notification; không tạo TT/final_grade hoặc công bố SV.
- CHANGES_REQUESTED giữ score/verified_by/verified_at NULL, căn cứ/reviewer ở approval/audit, đồng thời mở report thành CHANGES_REQUESTED để SV nộp version mới. Phiếu cũ và quyết định giữ nguyên, không cho dùng phiếu version cũ/ghi đè VERIFIED. Guard nguồn điểm dùng chung chặn submit/report review/evaluation nếu có TT APPROVED hoặc final_grade CALCULATED/APPROVED/LOCKED/PUBLISHED; cần workflow correction riêng, không xóa nguồn để lách.
- Revision của DTO phiếu SV tính sau khi che official score, không cung cấp hash trực tiếp từ điểm bí mật. SV vẫn scoreNULL/TTnull trước PUBLISHED; self_declared_score riêng giữ0/NULL chính xác. UI Khoa giữ drawer/ApprovalModal/routes/CSS; ô điểm/signer trống, snapshot cả report/phiếu/value, nhập căn cứ và retry stale phải đọc lại; VERIFIED read-only. Phê duyệt điểm TT vẫn disabled, không toast chốt điểm từ verify phiếu. Patch/baseline phase4a, không commit nguyên nguồn gốc.
- **152pytest PASS PG17(130.10s),152PASS PG18(150.19s)** và13Edge smoke PASS ở mã sửa bind cuối; Edge13 gồm12regression và Khoa nhập0/signer/reason→VERIFIED→gửi lại request CAS cũ409→reload readonly→SV official scoreNULL/TTnull, DB không sinh TT/final_grade, SMTP3thư. 8TS/lint/build/Ruff và Docker Linux API/web QA context PASS, CSS giữ nguyên. Không dùng lần thử lỗi làm PASS.
- Test đầy đủ phát hiện AmbiguousParameter text/varchar sau khi dùng status chung trong UPDATE/CASE timestamp; đã đổi bind datetime rõ kiểu, VERIFIED mới có verified_at và người xác minh, yêu cầu bổ sung không mang dấu đã xác minh. Không nới CHECK/validation hay bỏ test. Coverage72/124 declared,52thiếu; không phải nghiệm thu V1. Lock người dùng giữ nguyên hash617d783363c23b199434846f23da7cb498d0978f, không stage; còn warning bundle/Starlette/G31.
- **Tiếp theo**: phê duyệt/chấm điểm TT từ phiếu VERIFIED và báo cáo đạt, rubric/policy/grade version/reason/correction và ẩn SV tới PUBLISHED. PARTNER/member/posting/apply/quota/transfer, file_id ĐATN/biên bản, assignment ACL, concurrency độc lập và backup/retention còn thiếu. TC11/12 vẫn IN_PROGRESS; không kết luận Phase4 hoặc V1 hoàn chỉnh. Xem phase4a-company-verification.md, test-results/acceptance; không viết lại3C hoặc4A đã chốt.
- Probe Linux4A mới PASS scanner trước/sau restart, readiness/schema/SPA/proxy401/privateS3/restart DB+object persistence/SMTP/log ticket. Main PG17/18 sạch56bảng/roles8; bucket test rỗng; concurrency DB giữ audit/actors disabled/session revoked/roles0. Đã stop datn-qa và riêng PG18test55432, giữ volumes/data, không tác động host5432. Phiên sau up đúng QA theo operations, không chạy lại patch/connector hoặc seed dữ liệu giả; commit4A bằng tiêu đề xác minh phiếu DN/nguồn điểm, tra SHA qua git log, không push.

## Phase 4B — phê duyệt điểm TT EXTERNAL và lịch sử nguồn/chính sách

- Tiếp tục từ `07dbdbf`. POST /internship-placements/{id}/grade dành cho FACULTY đúng khoa/offering, nhận điểm Decimal 0..10 với tối đa 2 số lẻ, reason ít nhất 10 ký tự, expected_revision và expected_policy_revision. Khóa actor/session/recipient/enrollment/placement/offering/policy/source/files. Chỉ nhận EXTERNAL đang hoạt động, latest report VERIFIED, đúng phiếu VERIFIED và policy ACTIVE đã hiệu lực. Đọc bytes MinIO, so size/SHA của tài liệu nguồn trước INSERT; storage lỗi thì trả503, không ghi grade/event thành công.
- Tạo internship_grades APPROVED với exact evaluation, điểm, người và ngày duyệt. Snapshot report/evaluation/policy/revision/company_score/reason nằm trong audit append-only và approval cùng transaction; không thêm cột hoặc bịa version. Policy đổi sau duyệt không sửa snapshot. Chỉ một APPROVED mỗi placement; duplicate409 không ghi đè. Chặn tự duyệt điểm của chính mình và ADMIN bypass. Guard4A tiếp tục bảo vệ nguồn đã dùng; correction là bước riêng.
- GET /{id}/grades có page/count, chỉ Khoa đúng scope, JOIN tên cán bộ hoặc username thật. Legacy thiếu snapshot trảNULL. DTO Faculty có grading_policy thực; SV không có policy hoặc điểm chính thức trước PUBLISHED. Notification SV chỉ grade_id/placement_id/status. Không tạo final_grades hoặc tự COMPLETED placement/enrollment; chưa tổng hợp/khóa/công bố toàn hệ thống.
- UI giữ trang/drawer/ApprovalModal/routes/CSS. Component InternshipGradeApproval dùng policy/source thật, ô TT trống, modal giữ snapshot/căn cứ, reload được lịch sử/người duyệt/ngày/nguồn/policy version; APPROVED chỉ đọc. Điểm0 không bị coi là thiếu. Có error/loading/paging thực; grade history với SV trả403. FE gốc lưu patch/baseline phase4b, component/types mới tracked, giữ nguyên lock người dùng.
- **165 pytest PASS PG17 (205.64s), 165 PASS PG18 (199.82s)**; thêm13ca gồm12API và1race độc lập. Hai Faculty/hai session/hai connection cùng snapshot chỉ có1commit201,1duplicate409,1audit,1notification. Archive giữ evidence, disable actors/revoke sessions/remove grants và đánh file metadata DELETED trước cleanup S3. Fixture từng lỗi FK eligibility trước enrollment đã sửa theo thứ tự NULL→ACTIVE enrollment→link, không tắt trigger/check. PG18 targeted history/name JOIN PASS; race PG17 kiểm lại sau chuẩn hóa mã fixture PASS. **14 Edge smoke PASS** gồm13regression và TT0/reason→APPROVED→duplicate409→reload history→SV TTnull/history403. SMTP3thư,0final_grades; main fixture rollback và dọn exact keys.
- 8TS/lint/build/Ruff PASS; Linux API/web QA-context build PASS, CSS index-DcZYCec2.css giữ nguyên. Coverage74/126 declared,52thiếu, không phải nghiệm thu V1. Còn bundle/Starlette warning và lock thiếu optional Linux như G31; hash617d783363c23b199434846f23da7cb498d0978f không đổi/không stage. Xem phase4b-internship-grade-approval.md, test-results và UC16 IN_PROGRESS.
- **Tiếp theo**: PARTNER/partnership/member/posting/moderation/apply/consent/reserve72h/quota/transfer để đủ hai luồng TT; rubric/correction/grade version/tổng hợp final_grades sau đủ nguồn và duyệt/khóa/PUBLISHED riêng. File_id đề tài/tuần ĐATN/bài cuối kỳ/biên bản, ACL assignment và backup/restore/retention vẫn bắt buộc. Không công bố điểm từ APPROVED hoặc kết luận Phase4/V1 hoàn chỉnh. Không viết lại3C/4A/4B đã đạt; tra SHA qua git log.
- Probe Docker4B mới PASS Linux scanner trước/sau restart, readiness/schema/SPA/proxy401/privateS3/DB+object persistence/SMTP và loại ticket khỏi log. PG17/18 main sạch56 bảng/roles8, bucket test rỗng; archive giữ audit nhưng actors disabled/sessions revoked/roles0. Đã stop datn-qa và riêng PG18test55432, giữ data/volumes, không tác động host5432. Phiên sau up đúng QA theo operations; không apply lại patch/connector cũ. Commit4B riêng bằng tiếng Việt, không push hoặc commit .env/lock/source gốc không liên quan.

## Lát cắt Phase 4B follow-on — đính chính điểm TT trước khi tính điểm tổng kết

- Thêm `POST /api/v1/internship-placements/{id}/grade-corrections` cho FACULTY trong đúng faculty/offering scope. Bắt buộc score Decimal 0..10 tối đa 2 số lẻ, reason và `expected_revision`; không ADMIN bypass/tự chấm. Chỉ đính chính điểm TT EXTERNAL đang APPROVED, còn placement/enrollment hoạt động và phiếu VERIFIED có snapshot phê duyệt gốc.
- Trong một transaction, bản cũ chuyển `SUPERSEDED` nhưng giữ score/nguồn/người duyệt; tạo bản APPROVED mới cùng phiếu và snapshot policy gốc, kèm audit/approval events và notification không chứa điểm/lý do. History hiển thị đủ hai bản. Chặn điểm trùng, stale revision, thiếu snapshot và mọi final grade đã CALCULATED/APPROVED/LOCKED/PUBLISHED; không tạo/cập nhật `final_grades`, không công bố điểm.
- **16 pytest PASS trên PG17 QA** (2 test files, 40.34s), gồm quyền/validation, chuỗi nhiều correction giữ source/policy history, guard final grade và hai faculty trên hai connection cùng revision chỉ một correction thành công. Ruff targeted PASS. Cảnh báo còn lại là Starlette/httpx deprecation có sẵn; không chạy frontend/Edge/full suite.
- Không đổi schema/UI. Đây chỉ là đính chính thành phần internship trước khi tổng kết; phúc khảo và versioning `final_grades`, rubric, PARTNER và V1 vẫn chưa hoàn tất. QA dùng `datn-qa` DB/MinIO/ClamAV cô lập; không tác động `datn-*` app services.

## Phase 4B follow-on — gửi yêu cầu phúc khảo final grade

- Thêm `POST /api/v1/grades/{grade_id}/appeals` cho STUDENT đúng chủ sở hữu. `grade_id` phải là final grade `is_current` + `PUBLISHED`; `grade_type` chọn INTERNSHIP/THESIS/FINAL. Trong số ngày cấu hình được lưu ở `policy_snapshot.policy_json.appeal_window_days`; thiếu cấu hình hoặc quá hạn bị chặn. `grade_appeals` được tạo cùng audit/approval event, event gắn grade version qua `entity_version_id`; duplicate cùng grade_type bị chặn. Không sửa `final_grades`.
- Không đổi DDL. `PolicyConfig` nhận `appeal_window_days` tùy chọn (1–365) qua API tạo policy; form UI không đổi. Policy cũ không có cấu hình sẽ fail closed. UC-31 vẫn IN_PROGRESS; UC-32, resolve và `grade_change_requests`/versioning chưa làm.
- **37 pytest PASS PG17 (46.97s)** trên `test_academic.py`, `test_grade_appeals.py`, `test_internship_grade_approval.py`; Ruff targeted, `git diff --check`, OpenAPI route/schema check PASS. Warning backend Starlette/httpx có sẵn. Không tính pytest bỏ qua lúc QA DB chưa khởi động là PASS.
- File code/test: `backend/app/modules/grades/`, `backend/app/modules/academic/schemas.py`, `backend/app/main.py`, `backend/tests/test_grade_appeals.py`; contract/coverage và acceptance đã cập nhật. UI, GET điểm SV, resolve appeal và versioning chưa thuộc lát cắt.

## Phase 4B follow-on — sinh viên xem điểm đã công bố

- Thêm `GET /api/v1/grades/me` theo contract FE `{current, history, appeals}`. Query bị giới hạn theo `principal.user_id`; chỉ trả các version `PUBLISHED` của enrollment mới nhất có final-grade record, kèm phúc khảo enrollment đó. Nếu chưa có record, trả `current: null` cùng hai mảng rỗng. Snapshot được chuẩn hóa cho FE và `passed` tính theo ngưỡng đã lưu; snapshot sai trả lỗi domain.
- Test đúng role, ownership, bản hiện tại/lịch sử, lọc version chưa công bố, lịch sử phúc khảo, snapshot sai, ngưỡng trên điểm đã làm tròn và dữ liệu rỗng: **13 passed** trên PostgreSQL 17 QA. Ruff PASS; Pylance không có diagnostics ở source/router. Warning Starlette/httpx có sẵn.
- Không đổi DDL, UI hay sửa `frontend/package-lock.json`; OpenAPI, coverage và TC-89 cập nhật. UC-31 vẫn IN_PROGRESS (chưa có E2E toàn bộ); UC-32, resolve appeal, `grade_change_requests` và final-grade versioning còn TODO.
- Lát cắt dùng shape `{current, history, appeals}` hiện có của FE nên chọn enrollment mới nhất có final-grade record; xem xét trải nghiệm nhiều enrollment cần API/UI riêng, không suy diễn thành đã nghiệm thu toàn UC-31.

## Phase 4C — liên kết doanh nghiệp PARTNER (partnership + mời thành viên)

- Thêm `GET/POST /api/v1/partnerships`, `PATCH /api/v1/partnerships/{id}/approve`, `POST /api/v1/partnerships/{id}/members` (`backend/app/modules/internships/partnership_*.py`, đăng ký trong `main.py`). Chỉ TRAINING, không ADMIN bypass.
- Tạo liên kết PENDING: tái dùng `enterprises` theo mã số thuế (khác tên/không ACTIVE → 409), chặn trùng `reference_no`, file hợp đồng phải READY đã quét và là PDF/DOCX. Duyệt PENDING→ACTIVE cần `expected_revision`, chặn người tạo tự duyệt, liên kết đã hết hạn, trạng thái sai; ghi audit + approval.
- Mời thành viên: chỉ liên kết ACTIVE, user ACTIVE/INVITED chưa là thành viên; gửi SMTP thật trước, lỗi mail thì không tạo `enterprise_members`; thành viên tạo với `active=false`.
- Test: `tests/test_partnerships.py` 7 PASS; toàn bộ backend 188 PASS trên PG17 QA (sau khi bật MinIO/ClamAV QA). Chưa có UI, đăng tin/duyệt tin, nộp CV, quota/reserve/transfer, kích hoạt thành viên (PARTNER vẫn IN_PROGRESS, không phải nghiệm thu V1).

## Phase 4D — đăng tin tuyển dụng và kiểm duyệt tin (internship_postings)

- Thêm `GET/POST /api/v1/internship-postings`, `POST /api/v1/internship-postings/{id}/submit`, `PATCH /api/v1/internship-postings/{id}/moderate` (`backend/app/modules/internships/posting_*.py`, đăng ký trong `main.py`).
- Phân quyền theo scope: `enterprise` chỉ thành viên `active=true` của `enterprise_members` (tạo/gửi tin cần `ADMIN` hoặc `RECRUITER`) và chỉ thấy tin của doanh nghiệp mình; `faculty` kiểm duyệt tin (không ADMIN bypass); `student` chỉ thấy tin `PUBLISHED` còn hạn `due_at >= now()` thuộc liên kết `ACTIVE` còn hiệu lực, kèm `remaining_quota` tính từ `quota` trừ các đơn giữ chỗ/đã xác nhận.
- Workflow `DRAFT` / `REJECTED` → `PENDING_REVIEW` → `PUBLISHED` / `REJECTED`: từ chối bắt buộc `reason` (>=5 ký tự), duyệt công bố kiểm tra lại `enterprise_partnerships` đang `ACTIVE` còn hiệu lực (thỏa trigger `trg_posting_publish`), hỗ trợ `expected_revision`, ghi `audit_logs` và `approval_events`.
- Test: `tests/test_postings.py` 3 PASS trên PG17 QA (RBAC, scope isolation, inactive/viewer/partnership pending, lifecycle DRAFT→PENDING_REVIEW→REJECTED→PENDING_REVIEW→PUBLISHED, filter/search, suspended partnership). Chưa làm phần nộp CV, quota/reserve/confirm và UI.

## Phase 4E — nộp CV ứng tuyển và xem đơn ứng tuyển (PARTNER)

- Thêm `POST /api/v1/internship-postings/{posting_id}/apply` và `GET /api/v1/internship-applications` (`backend/app/modules/internships/application_*.py`, đăng ký trong `main.py`).
- Sinh viên nộp CV: yêu cầu role `STUDENT`, `consent_accepted=true`, lượt ghi danh `ACTIVE` thuộc đợt `OPEN`/`ACTIVE`, chưa có `internship_placements` `ACTIVE`/`PENDING`, CV chính chủ có file `READY` đã quét, tin `PUBLISHED` còn hạn (`due_at`) và liên kết `ACTIVE` còn hiệu lực; chặn nộp trùng (`409 ALREADY_APPLIED`); ghi `audit_logs` và `approval_events`.
- Xem danh sách đơn: `scope=student` chỉ xem đơn của mình; `scope=enterprise` chỉ thành viên `active=true` (có role `ENTERPRISE`) xem được đơn nộp vào tin của doanh nghiệp mình. Mở rộng `readable()` trong `files/service.py` để doanh nghiệp tải đúng CV của ứng viên nộp vào tin của mình (doanh nghiệp khác bị 404).
- Test: `tests/test_applications.py` 2 PASS trên PG17 QA (phân quyền, thiếu consent, CV người khác, nộp trùng, tin nháp, đã có placement ACTIVE, ACL tải CV của doanh nghiệp). Chưa làm quyết định DN, giữ chỗ 72h, xác nhận SV/Khoa tạo placement.

## Phase 4F — quyết định DN, giữ chỗ 72h, xác nhận SV và Khoa tạo placement PARTNER

- Thêm `PATCH /api/v1/internship-applications/{id}/decision`, `POST /api/v1/internship-applications/{id}/confirm`, `POST /api/v1/internship-applications/{id}/faculty-confirm` (`backend/app/modules/internships/application_*.py`).
- DN quyết định (`IN_REVIEW`/`INTERVIEW`/`REJECTED`/`RESERVED`): kiểm quyền `enterprise_members` active (`ADMIN`/`RECRUITER`) đúng doanh nghiệp, kiểm `expected_row_version`. Khi `RESERVED` khóa `internship_postings FOR UPDATE` kiểm tra quota (`STUDENT_CONFIRMED`, `CONFIRMED_BY_FACULTY`, hoặc `RESERVED` còn hạn `reserved_until > now()`), đặt `reserved_until = now() + 72h`, đầy quota trả `409 POSTING_QUOTA_FULL`.
- SV xác nhận (`CONFIRM`/`DECLINE`): kiểm tra chính chủ và chưa hết hạn 72h (quá hạn tự chuyển `EXPIRED` và trả `409 RESERVATION_EXPIRED`). Khi `CONFIRM`, khóa `course_enrollments` tránh race, chuyển `STUDENT_CONFIRMED` và tự động `EXPIRED` các đơn `RESERVED` khác của cùng enrollment để giải phóng quota.
- Khoa duyệt (`faculty-confirm`): kiểm scope `FACULTY`, đơn đang `STUDENT_CONFIRMED`, tạo `internship_placements` với `source='PARTNER'`, `status='ACTIVE'`, gửi thông báo `PLACEMENT_CONFIRMED` cho sinh viên, ghi `audit_logs` và `approval_events`.
- Test: `tests/test_application_flow.py` 2 PASS trên PG17 QA (quota đầy, từ chối trả quota, hết hạn 72h, confirm thu hồi đơn khác, khoa ngoài scope 404, khoa duyệt tạo placement PARTNER ACTIVE). Chưa làm transfer nơi thực tập, kích hoạt thành viên DN và UI.

## Phase 5A — danh mục đề tài, GVHD và đề xuất đề tài ĐATN

- Tạo module `backend/app/modules/theses/` (`schemas.py`, `proposal_service.py`, `router.py`, đăng ký trong `main.py`).
- API: `GET /api/v1/thesis/topics`, `GET /api/v1/thesis/advisors`, `GET/POST /api/v1/thesis/proposals`, `PATCH /api/v1/thesis/proposals/{id}/advisor-review`, `PATCH /api/v1/thesis/proposals/{id}/faculty-approve`.
- Nghiệp vụ: SV tạo/bổ sung đề xuất theo phiên bản (`topic_proposals` + `topic_proposal_versions`), bắt buộc `docx_file_id` chính chủ `READY` loại DOCX, kiểm tra GVHD có `staff_profiles` + role `ADVISOR` còn hiệu lực và chưa vượt `max_supervisions`. GVHD được phân công duyệt `SUBMITTED` → `ADVISOR_APPROVED`/`CHANGES_REQUESTED`/`REJECTED`; Khoa đúng phạm vi duyệt `ADVISOR_APPROVED` → `APPROVED` tự tạo `thesis_topics` (`APPROVED`), `thesis_assignments` (`ACTIVE`), và gửi thông báo `THESIS_PROPOSAL_APPROVED`.
- Mở rộng `readable()` trong `files/service.py` để GVHD được phân công và Khoa đúng phạm vi đọc được file DOCX thuyết minh đề tài.
- Test: `tests/test_thesis_proposals.py` 1 PASS trên PG17 QA (list advisors/topics, kiểm DOCX, revision 1→CHANGES_REQUESTED→revision 2→ADVISOR_APPROVED→FACULTY_APPROVED, ACL file DOCX, tạo topic & assignment). Chưa làm quản lý phân công, báo cáo tuần, nộp bài cuối kỳ và phản biện.

## Phase 5B — quản lý phân công ĐATN và báo cáo tiến độ tuần

- Thêm `assignment_service.py`, `weekly_service.py` trong `backend/app/modules/theses/`, bổ sung schemas trong `schemas.py` và routes trong `router.py`.
- API phân công: `GET /api/v1/thesis/assignments`, `PATCH /api/v1/thesis/assignments/{id}/advisor` (`FACULTY` đổi GVHD còn hiệu lực & chưa đầy `max_supervisions`), `PATCH /api/v1/thesis/assignments/{id}/defense-eligibility` (`ADVISOR` được giao hoặc `FACULTY` đúng khoa đặt `READY`/`NOT_READY` kèm lý do).
- API báo cáo tuần: `GET /api/v1/thesis/assignments/{id}/weekly-calendar`, `GET /api/v1/weekly-reports`, `POST /api/v1/thesis/assignments/{id}/weekly-reports/{week_no}/versions` (tạo phiên bản mới kèm `FILE` chính chủ `READY` hoặc `GITHUB` link, tự đánh dấu `is_late` nếu quá `effective_due_at`, khóa tuần khi đã `REVIEWED`/`CLOSED`), `POST /api/v1/weekly-report-versions/{version_id}/review` (đúng GVHD duyệt `APPROVED`/`NEEDS_REVISION`/`REJECTED`, gửi notification cho sinh viên).
- Mở rộng `readable()` trong `files/service.py` cho GVHD được giao và Khoa đúng phạm vi tải file minh chứng tuần.
- Test: `tests/test_thesis_weekly.py` 1 PASS trên PG17 QA (đổi GVHD thu hồi quyền GVHD cũ, nộp v1→NEEDS_REVISION→nộp v2→APPROVED→WEEK_LOCKED, ACL file tuần, set defense_eligibility). Chưa làm nộp bài ĐATN cuối kỳ, phản biện, hội đồng và điểm tổng kết.

## Phase 5C — nộp bài ĐATN cuối kỳ, đánh giá GVHD và phân công phản biện

- Thêm `submission_service.py` trong `backend/app/modules/theses/`, bổ sung schemas trong `schemas.py` và routes trong `router.py`.
- API bài nộp ĐATN: `GET/POST /api/v1/thesis/assignments/{id}/submissions`, `PATCH /api/v1/thesis/submissions/{id}/verify` (nộp theo phiên bản `thesis_submission_versions` với file `READY` PDF/DOCX/PPTX, Khoa xác minh `CHANGES_REQUESTED`/`VERIFIED`, khóa nộp lại sau `VERIFIED`).
- API đánh giá GVHD: `GET /api/v1/advisor-evaluations`, `POST /api/v1/thesis/assignments/{id}/advisor-evaluation` (chấm theo `rubric_items`, tổng điểm 0..10, chặn nộp trùng).
- API phản biện: `GET/POST /api/v1/reviewer-assignments`, `POST /api/v1/reviewer-assignments/{id}/evaluation` (Khoa phân công phản biện độc lập khác GVHD, thỏa trigger `trg_independent_reviewer`, gửi thông báo `REVIEWER_ASSIGNED`; phản biện nộp kết luận `ACCEPT`/`REVISION_REQUIRED`/`NOT_READY` và rubric).
- Mở rộng `readable()` trong `files/service.py` để phản biện được phân công, GVHD và Khoa đọc được `report_file_id` và `slide_file_id`.
- Test: `tests/test_thesis_submissions_review.py` 1 PASS trên PG17 QA. Chưa làm Phase 6 (Hội đồng bảo vệ) và Phase 7 (Tổng hợp/khóa/công bố điểm & phúc khảo).

## Phase 6 — hội đồng bảo vệ ĐATN (defense panels, schedules, scores, minutes)

- Tạo module `backend/app/modules/defenses/` (`__init__.py`, `schemas.py`, `service.py`, `router.py`, đăng ký trong `main.py`).
- API hội đồng & lịch: `GET/POST /api/v1/defense/panels` (kiểm tra `staff_profiles` ACTIVE + vai trò `PANEL` còn hiệu lực), `GET/POST /api/v1/defense/schedules`, `PATCH /api/v1/defense/schedules/{id}/reschedule` (chỉ xếp lịch khi `defense_eligibility='READY'` cùng `offering_id`, bắt lỗi GiST exclusion trả `409 SCHEDULE_CONFLICT`).
- API chấm điểm & biên bản: `POST /api/v1/defense/schedules/{id}/scores` (thành viên `panel_members` active chấm điểm `council_scores` + `council_score_items`), `POST /api/v1/defense/schedules/{id}/minutes` (`CHAIR`/`SECRETARY` hoặc `FACULTY` lập biên bản, hỗ trợ `signed_file_id` READY), `PATCH /api/v1/defense/schedules/{id}/close` (đóng phiên `COMPLETED` sau khi đủ biên bản & điểm).
- Mở rộng `readable()` trong `files/service.py` cho `defense_minutes.signed_file_id` (sinh viên, thành viên hội đồng, Khoa đúng phạm vi).
- Test: `tests/test_defenses.py` 1 PASS trên PG17 QA (tạo panel, chặn chưa READY, chặn trùng phòng GiST 409, ngoài hội đồng chấm 403, chấm điểm, lưu biên bản + tải file ACL, đóng phiên). Chưa làm Phase 7 (tổng hợp/duyệt/khóa/công bố `final_grades`, xử lý phúc khảo & `grade_change_requests`).

## Phase 7A — tổng hợp, tính điểm, duyệt, khóa và công bố điểm tổng kết

- Mở rộng module `backend/app/modules/grades/` (`schemas.py`, `service.py`, `router.py`).
- API: `GET /api/v1/grades`, `POST /api/v1/grades/recalculate`, `POST /api/v1/grades/{id}/approve`, `POST /api/v1/grades/{id}/lock`, `POST /api/v1/grades/{id}/publish` (phân quyền `TRAINING`/`FACULTY` theo phạm vi khoa/đợt học phần).
- Nghiệp vụ: tính điểm tổng hợp từ `internship_grades` (`APPROVED`), `advisor_evaluations`, trung bình `council_scores` (`SUBMITTED`/`CONFIRMED`) theo `grading_policies` hiệu lực và làm tròn theo `policy_json` (`digits`, `round_mode`), lưu `policy_snapshot`; trạng thái `INCOMPLETE` → `CALCULATED` → `APPROVED` → `LOCKED` → `PUBLISHED`; bỏ qua bản ghi đã `LOCKED`/`PUBLISHED` khi recalculate để tuân thủ trigger `trg_guard_final_grade`; gửi notification `GRADE_PUBLISHED`, ghi `audit_logs` và `approval_events`.
- Test: `tests/test_final_grades.py` và `tests/test_grade_appeals.py` 14 PASS trên PG17 QA. Chưa làm Phase 7B (xử lý phúc khảo `grade_appeals` và áp dụng `grade_change_requests`).

## Phase 7B — xử lý phúc khảo điểm và áp dụng điều chỉnh phiên bản điểm

- Mở rộng module `backend/app/modules/grades/` (`schemas.py`, `service.py`, `router.py`).
- API: `GET /api/v1/grade-appeals`, `PATCH /api/v1/grade-appeals/{id}/resolve`, `GET /api/v1/grade-change-requests`, `POST /api/v1/grade-change-requests/{id}/apply`.
- Nghiệp vụ: `TRAINING`/`FACULTY` đúng phạm vi xử lý phúc khảo `SUBMITTED`/`IN_REVIEW` → `ACCEPTED`/`REJECTED` (chặn xử lý trùng `409 APPEAL_ALREADY_RESOLVED`); khi `ACCEPTED` tự động tạo `grade_change_requests` trạng thái `APPROVED` gắn `old_grade_id`. Khi `apply`, khóa `course_enrollments` và `final_grades` gốc, tính lại `datn_score`/`final_score`/`final_display_score` theo `policy_snapshot`, chuyển bản cũ `is_current=false` và chèn phiên bản mới `version + 1` (`PUBLISHED`, `is_current=true`), cập nhật `grade_change_requests` → `APPLIED`, gửi notification và ghi `audit_logs`/`approval_events`.
- Test: `tests/test_grade_change_requests.py` 1 PASS trên PG17 QA (nộp 2 phúc khảo, từ chối 1 + chặn xử lý lại, chấp nhận 1 tạo `grade_change_requests`, áp dụng tạo `final_grades` v2 giữ nguyên lịch sử v1 cho `/grades/me`).

## Bổ sung Phase 4 — doanh nghiệp nộp phiếu đánh giá thực tập

- Mở rộng `backend/app/modules/internships/` (`submission_schemas.py`, `evaluation_service.py`, `placement_router.py`).
- API: `POST /api/v1/internship-placements/{placement_id}/evaluation` cho thành viên hoạt động của doanh nghiệp (`enterprise_members.active=true`, không phải `VIEWER`) nộp điểm và nhận xét kèm `signed_file_id` ở trạng thái `READY` cho lượt thực tập `ACTIVE`; chặn nộp trùng (`409 EVALUATION_ALREADY_SUBMITTED`), gửi thông báo `COMPANY_EVALUATION_SUBMITTED` và ghi `audit_logs`.
- Test: `tests/test_company_evaluation_submit.py` 1 PASS trên PG17 QA.

## Hoàn thiện Phase 7 & 8 — Dashboard SQL thật, chuyển nơi thực tập, đồng bộ Frontend file_id, Scheduler & Xuất báo cáo CSV

- **Dashboard SQL thật (`backend/app/modules/dashboard/`)**:
  - API `GET /api/v1/dashboard/{role}` truy vấn PostgreSQL thật cho các vai trò `STUDENT`, `FACULTY`, `ADVISOR`, `ENTERPRISE`, `ADMIN`, `TRAINING`, `REVIEWER`, `PANEL`; kiểm tra đúng vai trò từ DB, cách ly dữ liệu theo khoa/doanh nghiệp và không rò rỉ điểm chưa `PUBLISHED` cho sinh viên.
  - Sửa `frontend/src/pages/student/StudentDashboardPage.tsx` bổ sung trạng thái rỗng an toàn khi sinh viên chưa có `enrollment`.
  - Test: `tests/test_dashboard.py` 2 PASS trên PG17 QA.
- **Đồng bộ Enterprise Partnership & Chuyển nơi thực tập (UC-13)**:
  - Bổ sung alias router `/api/v1/enterprise-partnerships` (`invite-member`) khớp frontend và giữ nguyên `/api/v1/partnerships`.
  - Thêm `POST /api/v1/internship-placements/{placement_id}/transfer` cho `FACULTY` đúng phạm vi, kiểm tra nguồn `APPROVED`/`CONFIRMED_BY_FACULTY` khớp doanh nghiệp mới, chuyển placement cũ sang `TRANSFERRED` và tạo placement `ACTIVE` mới, ghi `audit_logs`, `approval_events`, `notifications`.
  - Frontend: sửa `EnterpriseInternsPage.tsx` dùng `FileUploadDropzone` thật (`signed_file_id`) và bỏ prefill `8.5`; sửa `EnterpriseApplicantsPage.tsx` truyền `cv_file_id` cho `FilePreview`.
  - Test: `tests/test_placement_transfer.py` + `tests/test_partnerships.py` 8 PASS trên PG17 QA.
- **Đồng bộ toàn bộ Frontend ĐATN & Hội đồng với Backend thật**:
  - Cập nhật `frontend/src/features/theses/api.ts`, `ThesisPage.tsx`, `WeeklyReportsPage.tsx`, `AdvisorProposalsPage.tsx`, `AdvisorWeeklyReportsPage.tsx`, `FacultyProposalsPage.tsx`, `FacultyDefensesPage.tsx` dùng `docx_file_id`, `file_id`, `report_file_id`, `slide_file_id` thật và bỏ các giá trị hardcode (`usr-advisor-1`, `usr-panel-1`, `usr-faculty-1`).
- **Scheduler bảo trì & Xuất báo cáo CSV (UC-24, UC-33, UC-35, TC-64)**:
  - Thêm `backend/app/modules/notifications/scheduler.py` và `POST /api/v1/notifications/run-maintenance` (`ADMIN`): tự động hết hạn giữ chỗ 72h (`EXPIRED`) giải phóng quota và gửi thông báo nhắc hạn/trễ hạn báo cáo tuần (chống gửi trùng trong 24h).
  - Thêm `backend/app/modules/reports/` với `GET /api/v1/reports/{internships,thesis-progress,grades}.csv` xuất UTF-8 BOM, chống CSV formula injection và cách ly theo phạm vi `FACULTY`/`TRAINING`.
  - Test: `tests/test_scheduler_and_reports.py` 1 PASS trên PG17 QA.
- **Kiểm thử tổng hợp cuối phiên**:
  - `backend/.venv/Scripts/python.exe scripts/run_qa_tests.py`: **206 passed** trên PostgreSQL 17 Docker QA (cùng MinIO & ClamAV thật).
  - `ruff check .`: **All checks passed**.
  - `npm.cmd test --prefix frontend`: **8 passed**.
  - `npm.cmd run lint --prefix frontend` (`tsc --noEmit`) & `npm.cmd run build --prefix frontend`: **PASS**.
  - OpenAPI & Coverage (`docs/api/openapi.json`, `docs/api/coverage.md`): **125/126** endpoint frontend đã khai báo (còn 1 `PATCH /student-cvs/{cvId}/default` đã bỏ theo G46).
  - Ghi chú còn lại: chưa chạy lại browser E2E (`scripts/run_qa_tests.py --browser`) cho các màn hình ĐATN/Hội đồng/Điểm sau khi đồng bộ và chưa diễn tập backup/restore trên môi trường production.

## Cập nhật nghiệm thu QA Stack, Backup/Restore và Ma trận V1.2 (15/11/2026)

- **Kiểm thử E2E Browser (`run_qa_tests.py --browser`)**: PASS trên Edge headless + PostgreSQL 17 Docker (`datn-qa`), mọi fixture và transaction được rollback sạch.
- **Diễn tập Backup/Restore (`scripts/verify_backup_restore.py`)**: PASS (`pg_dump -Fc` + `pg_restore` toàn bộ 57 bảng, 8 roles, trigger/index/constraint/policy, dọn DB tạm).
- **Kiểm tra QA Stack Docker Compose (`scripts/check_qa_stack.py`)**: PASS toàn bộ 6 dịch vụ (`db`, `minio`, `clamav`, `api`, `web`, `mailpit`), xác nhận ClamAV Linux, private MinIO, persistence sau restart, SPA fallback, `/api/v1` proxy và Mailpit SMTP.
- **Tài liệu nghiệm thu**: Đã cập nhật [acceptance-matrix.md](file:///c:/Users/admin/Downloads/DATN/docs/testing/acceptance-matrix.md) và [test-results.md](file:///c:/Users/admin/Downloads/DATN/docs/testing/test-results.md).
- **Lưu ý còn lại**: Còn một số luồng phụ chưa chạy browser click-through riêng cho toàn bộ 8 vai trò (đã có backend pytest PASS); `frontend/package-lock.json` của người dùng được giữ nguyên không sửa đổi/commit.

## Sửa đồng bộ luồng Doanh nghiệp – Khoa – Admin (15/11/2026)

- **Backend (`partnership_schemas.py`, `partnership_service.py`, `partnership_router.py`, `auth/service.py`)**:
  - Cho phép cả `TRAINING` và `FACULTY` quản lý liên kết doanh nghiệp; cho phép `ENTERPRISE` xem liên kết của chính doanh nghiệp mình trên `GET /api/v1/partnerships` (không bị 403 trên trang Hồ sơ doanh nghiệp).
  - Mở rộng `invite_member` nhận `user_id` hoặc `email` (tự tạo tài khoản `INVITED` + vai trò `ENTERPRISE` nếu chưa có), sinh token thật trong `auth_action_tokens` và gửi link `/account/activate`.
  - Tự động bật `enterprise_members.active = true` khi kích hoạt qua `/api/v1/auth/accept-invitation` (tài khoản mới) hoặc `POST /api/v1/enterprise-partnerships/activate-member` (tài khoản đã `ACTIVE`).
- **Frontend (`internships/api.ts`, `ActivateAccountPage.tsx`, `FacultyPartnershipsPage.tsx`)**:
  - Bổ sung modal mời nhân sự HR (Email, Họ tên, Vai trò DN) khi bấm "Mời nhân sự HR", và hỗ trợ `mode=enterprise-activate` trên trang kích hoạt.
- **Kiểm thử**: `run_qa_tests.py` (5 file liên kết/tuyển dụng/ứng tuyển/đánh giá DN) **17 passed** trên PostgreSQL 17 Docker; `ruff check backend` **PASS**; `tsc --noEmit` & `vite build` **PASS**.

## Mô hình 1 Doanh nghiệp – 1 Tài khoản và tự động khóa DN khi Admin khóa user (15/11/2026)

- **Backend (`partnership_service.py`, `admin/service.py`)**:
  - Giới hạn mỗi doanh nghiệp liên kết chỉ được cấp tối đa 1 tài khoản truy cập (`409 ENTERPRISE_ACCOUNT_EXISTS`).
  - Khi `ADMIN` đổi trạng thái tài khoản doanh nghiệp sang `LOCKED`/`SUSPENDED`/`DISABLED`, hệ thống tự động đặt `enterprise_members.active = false`, `enterprises.status = 'SUSPENDED'`, `enterprise_partnerships.status = 'SUSPENDED'`, đóng các tin tuyển dụng `DRAFT`/`PENDING_REVIEW`/`PUBLISHED` sang `CLOSED` và ghi audit log; đồng thời giữ nguyên `internship_placements` của sinh viên đang thực tập. Khi `ADMIN` mở lại `ACTIVE`, khôi phục `enterprises` và `enterprise_partnerships` (nếu còn hạn và đã từng duyệt).
- **Kiểm thử**: `run_qa_tests.py` (7 file liên kết/tuyển dụng/ứng tuyển/đánh giá DN/admin pagination/role management) **29 passed** trên PostgreSQL 17 Docker; `ruff check backend` **PASS**.

## Chuyển luồng Đào tạo lập DN → Khoa duyệt → Thông báo Đào tạo → Cấp tài khoản DN (15/11/2026)

- **Backend (`partnership_service.py`)**:
  - `create_partnership` và `invite_member`: chỉ cho phép `TRAINING` (Phòng Đào tạo); khi tạo mới `PENDING` tự động gửi thông báo `PARTNERSHIP_PENDING_APPROVAL` tới `FACULTY`.
  - `approve_partnership`: chỉ cho phép `FACULTY` (Quản lý Khoa) duyệt `PENDING` → `ACTIVE`; tự động gửi thông báo `PARTNERSHIP_APPROVED` tới người tạo và toàn bộ `TRAINING`.
- **Frontend (`AppShell.tsx`, `router.tsx`, `FacultyPartnershipsPage.tsx`)**:
  - Thêm mục menu & route `/training/partnerships` cho `TRAINING` (nút Thêm đối tác liên kết + nút Gửi Email tài khoản DN khi đối tác đã `ACTIVE`).
  - Trang `/faculty/partnerships` của `FACULTY` hiển thị danh sách chờ duyệt và nút "Duyệt & Kích hoạt ACTIVE".
- **Kiểm thử**: `run_qa_tests.py` (7 file liên kết/tuyển dụng/ứng tuyển/đánh giá DN/admin/role) **29 passed** trong 42.00s trên PostgreSQL 17 Docker; `ruff check backend`, `tsc --noEmit`, `vite build` đều **PASS**.

## Dọn sạch thư mục dữ liệu giả `frontend/src/mocks/` (15/11/2026)

- Đã rà soát toàn bộ `frontend/src`, `backend/app` và `tests/e2e`, xác nhận không còn bất kỳ import hay tham chiếu nào tới `frontend/src/mocks/` (`db.ts`, `install-mock.ts`, `router.ts`).
- Đã xóa sạch thư mục untracked `frontend/src/mocks/` khỏi working tree (không ảnh hưởng tới Frontend, Backend, API hay Database).
- **Kiểm thử sau khi xóa**: `tsc --noEmit` **PASS**, `vite build` **PASS** (2.395 module), `npm.cmd test --prefix frontend` **8/8 PASS**.

## Phân hệ AI kiểm tra tương đồng — Phase 8 (25/11/2026)

Nghiệm thu MVP đang ở trạng thái **PARTIAL**. Hồi quy kỹ thuật áp dụng cho QA tổng hợp. Dữ liệu thật vẫn OFF và UAT cần xác nhận của người có quyền. Kết quả thực tế và các gate còn mở nằm trong [bằng chứng Phase 8](ai/test-evidence/phase-08.md).
