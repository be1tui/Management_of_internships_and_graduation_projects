# Chạy và kiểm chứng hệ thống

Backend đang triển khai theo phase; xem progress trước khi sử dụng. Không có dữ liệu demo hoặc tài khoản mặc định.

## Docker (cần Docker Desktop/daemon hoạt động)

1. Sao chép `.env.docker.example` thành `.env.docker`; nhập secret riêng cho PostgreSQL, JWT (ít nhất 32 ký tự), MinIO. Không thay `.env` SMTP đang có.
2. Dev: `docker compose --env-file .env.docker -f compose.yaml -f compose.dev.yaml --profile dev up --build`.
3. Production: `docker compose --env-file .env.docker up --build -d`; đặt reverse proxy HTTPS ngoài web, WEB_ORIGIN đúng origin HTTPS và COOKIE_SECURE=true.
4. Web localhost:3000; API localhost:8000/docs trong dev; Mailpit localhost:8025. DB dev localhost:5433 (khác PostgreSQL host 5432).
5. `docker compose --env-file .env.docker logs migrate api` để kiểm migration/health; `/health/live` chỉ liveness; `/health/ready` phải kiểm DB, revision và bucket thật.

DB volume và MinIO volume bền vững. Không dùng `down -v`, DROP, TRUNCATE hoặc import lại DA.sql trên DB có bảng. Compose không mount DA.sql vào entrypoint PostgreSQL.

MinIO hiện dùng credential riêng của deployment nhưng cùng root key giữa initializer/API; cần cấp service account chỉ quyền bucket trước production. Bucket có anonymous policy sẽ làm initializer dừng, không tự đổi permission hoặc xóa object.

## Migration

- DB rỗng: `python -m alembic upgrade head` trong backend, dùng DATABASE_URL và các biến backend bắt buộc.
- DB đã import DA.sql: cùng lệnh trên, migration so sánh catalog với manifest trước khi ghi revision; giữ dữ liệu và không chạy lại DDL. Mismatch bất kỳ cột/constraint/index/trigger/function sẽ dừng.
- DB đã ở head: lệnh upgrade vẫn kiểm schema drift. `python scripts/check_schema.py` kiểm read-only bổ sung.
- Không có downgrade phá dữ liệu. Manifest canonical đã kiểm PG17 Docker và PG18 host: NOT NULL qua attnotnull; CHECK/FK/UNIQUE/exclusion/trigger/functions giữ nguyên.
- `backend/alembic/baseline/DA.sql` là bản sao byte-identical của nguồn chuẩn. Không sửa bản nguồn hoặc bỏ constraint để qua test.

## Backend trên host Windows

```powershell
python -m venv backend/.venv
backend/.venv/Scripts/python.exe -m pip install -e 'backend[test]'
# Nạp DATABASE_URL, JWT_SECRET, STORAGE_* vào environment bằng cơ chế quản lý secret.
cd backend
.venv/Scripts/python.exe -m alembic upgrade head
.venv/Scripts/python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --no-access-log
```

Session SQLAlchemy per request; service commit mutation, dependency rollback khi exception/đóng session. Models reflect đúng 57 bảng lazily, không có create_all hoặc seed từ source frontend. Read DTO phải whitelist, không serialize password_hash/refresh hash.

## Kiểm thử cô lập

```powershell
backend/.venv/Scripts/python.exe scripts/start_test_postgres.py
backend/.venv/Scripts/python.exe scripts/prepare_test_databases.py datn_tests datn_adopt
$env:TEST_DATABASE_URL='postgresql+psycopg://datn_test@127.0.0.1:55432/datn_tests'
cd backend
.venv/Scripts/python.exe -X utf8 -m pytest -q
.venv/Scripts/python.exe -m ruff check .
.venv/Scripts/python.exe scripts/export_openapi.py
```

Cluster test chỉ listen loopback:55432, trust auth chỉ dành test. Không dùng test cluster này cho app/deploy. Fixture rollback cả transaction ngoài, kể cả khi service commit; test adoption rollback cả DDL và sentinel. Không có cleanup bằng DROP. Dừng bằng pg_ctl theo đường dẫn in bởi script, không xóa data.

Frontend: `npm.cmd ci`, `npm.cmd run lint`, `npm.cmd run build`, `npm.cmd test`. Browser Network phải thấy request /api/v1 thật, không có mock adapter.

## Bootstrap và xác thực

- `docker compose --env-file .env.docker exec api python scripts/bootstrap_admin.py` (terminal interactive), hoặc chạy script trong backend trên host. Chỉ admin đầu tiên; người vận hành xác minh danh tính/email trước. Mật khẩu nhập ẩn, không truyền qua argument/env, không tài khoản demo.
- JWT secret và DB/storage secret là bắt buộc; app không đọc tự động `.env` SMTP của người dùng. Docker lấy đúng biến từ `--env-file`; SMTP_* có thể cấu hình thêm vào file này để dùng dịch vụ SMTP thực; dev mặc định Mailpit.
- Mọi call auth bằng browser đi cùng origin. Axios gửi `X-DATN-CSRF: 1`; POST login/refresh/action-token bắt buộc header này, reject cross-site/origin khác WEB_ORIGIN. Không bật CORS wildcard.
- Refresh cookie HttpOnly/SameSite Strict/Secure trong HTTPS, access token chỉ trong memory. Bản refresh cũ dùng lại sẽ revoke cả family, gồm access JWT của session mới.
- GET /me JOIN profile thật. PATCH /me không sửa email/role/status/học vụ. Password change/reset/email change thu hồi toàn bộ phiên.
- Admin mời school user qua POST /api/v1/admin/users/invite; SMTP phải nhận thư trước khi commit. ENTERPRISE cần partnership workflow riêng (chưa triển khai); không có public register.
- Quên mật khẩu trả 202 với nội dung điều kiện giống nhau cho mọi identifier; thất bại SMTP được audit RESET_EMAIL_FAILED, token chưa gửi bị vô hiệu, không khẳng định đã gửi. Chưa có outbox/retry tự động.
- E2E: `npm.cmd ci --prefix tests/e2e`, cài Edge, rồi `backend/.venv/Scripts/python.exe -X utf8 scripts/run_auth_e2e.py`. Script dùng test DB cố định và rollback tất cả dữ liệu browser; không dùng app DB.
- File frontend gốc vẫn untracked theo baseline ban đầu. Patch của phiên ở docs/changes/phase2-frontend.patch; `git apply` chỉ cần khi phục hồi nguồn gốc. Không apply lại lên source đã sửa. Script connect_frontend_auth kiểm SHA trước khi sửa, giữ bản gốc trong tests/.runtime (không commit).

## Học vụ và import ghi danh

- TRAINING vào Đợt học phần → Danh mục học vụ để tạo/xem khoa, chương trình, lớp và học kỳ từ nguồn chính thức. Chọn danh mục cha từ DB, tạo lần lượt khi hệ thống rỗng. Khoa/học kỳ cần TRAINING toàn trường; chương trình/lớp cần quyền khoa tương ứng, grant riêng offering không cấp quyền tạo danh mục. Admin cần grant TRAINING thực nếu làm tác vụ học vụ. Swagger vẫn có 4 POST tương đương. Chưa hỗ trợ sửa/xóa qua UI.
- POST /academic/students cần email/username/mã SV/lớp/họ tên chính thức và reason, gửi invite thực trước commit. Không lấy nguồn mock làm hồ sơ. POST /academic/staff nay bắt buộc reason, user INVITED/ACTIVE có role cán bộ còn hiệu lực đúng khoa; role offering phải thuộc khoa được chọn. Không cấp account/role hoặc gửi mail từ tạo staff profile.
- Mở đợt trên UI Đào tạo bằng khoa/học kỳ thật. Đợt được tạo DRAFT; chuyển OPEN có quyết định, ban hành policy đúng offering rồi ACTIVE. Không gắn term/faculty giả mặc định.
- Eligibility: trong trang import chọn “Điều kiện tham gia học phần”, chọn offering, nhập CSV UTF-8 hoặc XLSX có header student_code,status,reason (1–500 dòng/2 MB; các ô text). PREVIEW không ghi, COMMIT đúng file/token mới ghi toàn bộ. Trạng thái nhập PENDING/APPROVED/REJECTED; OVERRIDDEN dùng nút Ngoại lệ và modal reason. Có filter/search/paging server và người duyệt thật. Chỉ OPEN/ACTIVE cho sửa; đợt đóng chỉ xem. API JSON /academic/eligibility/import vẫn hoạt động, file endpoint /academic/eligibility/import-file. Không tự tạo enrollment; ghi danh là bước sau.
- Trang TrainingImport chỉ **ghi danh user đã có profile và eligibility**, không bulk tạo tài khoản. Chọn offering OPEN/ACTIVE; CSV UTF-8/XLSX 3 cột text `mã SV,họ tên,lớp`, không header; CSV tên có dấu phẩy cần dấu nháy kép. 1–500 dòng, file tối đa 2 MB, không công thức/macro/external links. XLSX mã SV phải lưu text để giữ số 0 đầu.
- Preview không ghi. Token ký 10 phút gắn payload và state; phải preview lại khi đổi file/quyết định/hồ sơ. Commit transaction toàn file; errors không bỏ qua âm thầm các dòng sai. Hết enrollment_deadline bị chặn.
- Bulk SV, admin paging, catalog và eligibility đã triển khai; hồ sơ SV có danh sách/đính chính tên/lời mời bên dưới. Bulk staff, chuyển lớp/khoa, quản lý role/phạm vi và các bảng nghiệp vụ khác còn cần làm.

### Bulk tài khoản SV (đã triển khai Phase2C)

- Trong TrainingImport chọn “Cấp tài khoản từ danh sách chính thức”. Chọn lớp có sẵn trong phạm vi TRAINING, ghi nguồn/lý do và xác nhận đã đối chiếu hồ sơ chính thức.
- CSV UTF-8/XLSX có header `student_code,full_name,email,username`, tối đa 500 hồ sơ/2 MB; mã SV là text; không có mật khẩu hay role trong file. Tên chứa dấu phẩy phải được quote trong CSV.
- POST /academic/student-accounts/import-file với multipart class_id/reason/source_verified/file/mode. JSON tương đương tại /import. Preview trả lỗi từng dòng và token 10 phút; COMMIT gửi lại cùng dữ liệu/token. Identity đã có đúng toàn bộ trường được giữ nguyên, mâu thuẫn không tự merge.
- Kết quả chỉ tạo INVITED, password NULL, role STUDENT scoped khoa; không tự approved eligibility/enrollment. Không gửi email khi import. Sau đó nhấn gửi lời mời: POST /academic/student-accounts/{id}/send-invite, kiểm scope và SMTP thật; số sent chỉ tăng khi server xác nhận. Không chèn account demo.
- Backup/outbox/bulk staff/UI CRUD danh mục và pagination đầy đủ vẫn cần làm. Patch phase2c áp dụng lên nguồn sau patch phase2b, không apply lại lên source đang sửa.

### Admin server tables

- /admin/users dùng page/page_size (1–100)/search/status/sort; sort gồm created_at/full_name/email/username/last_login_at/status, prefix - là DESC. /admin/audit-logs dùng search/entity/action/sort (created_at/action/entity/actor_name). Tổng meta là COUNT sau cùng filter.
- UI AdminUsers và Audit dùng metadata server; đổi search/sort/status reset page1. Vai trò trong search chỉ là role còn hiệu lực. Input không có quyền vẫn 403; invalid sort/filter/page 422, không fallback mock.
- CSV nút “Xuất trang hiện tại” chỉ chứa trang đang xem; export tất cả records chưa triển khai. Không dùng file này làm báo cáo tổng khi chưa tải đầy đủ.
- E2E PG17: `backend/.venv/Scripts/python.exe -X utf8 scripts/run_qa_tests.py --browser`; source UI qua Vite/API host, DB PostgreSQL17 Docker, SMTP receiver TCP riêng. Docker Nginx/health/persistence có probe riêng; không đồng nhất hai kiểu kiểm thử.

## Backup/restore

Phase3A file/CV: xem [contract và vận hành file](phase3-files.md). Compose nay có ClamAV thật, cần đủ RAM và mạng để freshclam cập nhật; upload bị chặn khi scanner lỗi hoặc daily signature >72 giờ. QA file test dùng MinIO19000/ClamAV13310 loopback và bucket datn-file-tests riêng, cần up hai service trước pytest/Edge. Không chạy suite file với storage production. `/health/ready` vẫn kiểm DB/schema/storage, không biểu diễn tình trạng quét. Nginx log loại bỏ query ticket; không bật access log đầy đủ cho content URLs.

Phase3B: xem [luồng DN tự tìm và mapping SQL](phase3b-external.md). SV chọn lượt học đang hoạt động, upload giấy tiếp nhận rồi gửi hồ sơ; Khoa đúng scope chọn Bắt đầu xác minh, sau đó kết luận bằng modal lý do. APPROVED mới sinh placement, không mời/cấp member DN. CHANGES_REQUESTED bổ sung bằng hồ sơ mới liên kết hồ sơ cũ để giữ lịch sử. Log Node của smoke mới ở tests/.runtime/external-company-browser.log, kết quả ignored; không commit nội dung file/DB fixture.

Phase3C: xem [bộ hồ sơ thực tập cuối kỳ](phase3c-internship-submissions.md). Placement EXTERNAL ACTIVE: SV nộp báo cáo/phiếu riêng và minh chứng file_id hoặc URL; Khoa đối chiếu đúng version với reason. Bổ sung tạo bản mới, không ghi đè hồ sơ cũ. Điểm tự khai không phải điểm chính thức, xác minh hồ sơ không tự xác nhận phiếu hoặc chốt TT. API read có paging/search, lịch sử endpoint riêng; chưa mở scope enterprise/PARTNER. Log smoke mới tests/.runtime/internship-submission-browser.log, fixture rollback/exact object cleanup.

Phase4A: [đối chiếu phiếu DN](phase4a-company-verification.md). Khoa chỉ mở xác minh phiếu khi latest report VERIFIED; nhập điểm trên phiếu và signer đã đối chiếu, ghi căn cứ trong modal. Không prefill điểm tự khai. Yêu cầu bổ sung mở report để SV nộp version mới; xác minh phiếu không phê duyệt TT. GRADING_PROTECTED cần workflow correction riêng, không chỉnh trực tiếp dữ liệu lịch sử. Log smoke tests/.runtime/company-verification-browser.log (ignored).

Phase4B: [phê duyệt điểm TT nội bộ](phase4b-internship-grade-approval.md). Khoa cần policy ACTIVE đã hiệu lực, đúng latestreport/phiếuVERIFIED, nhậpTT/reason riêng; snapshot CAS không nâng theo refetch. Duyệt nội bộ không công bố SV. Lịch sử chỉ Khoa, correction chưa mở. Log tests/.runtime/internship-grade-approval-browser.log; race archive giữ audit/actorsdisabled/fileDELETED, không xóaDB/vôhiệutrigger để dọn. Không chạy probe restart trong khi suites đang chạy; gradeAPI kiểmbytesS3 nguồn, storage lỗi thì chưa duyệt.

Chưa có job backup và chưa nghiệm thu restore. Không hiển thị trạng thái backup thành công. Khi vận hành: bảo trì ngừng ghi, pg_dump custom-format bằng công cụ PostgreSQL đúng phiên bản và sao chép MinIO objects/metadata nhất quán; mã hóa, giới hạn truy cập, kiểm checksum. Phục hồi vào DB/bucket mới, kiểm `check_schema.py`, đếm bản ghi, file checksum và workflow trước khi đổi traffic. Không restore đè DB đang có dữ liệu. Tự động hóa và diễn tập restore còn TODO.

## QA Docker riêng

- Phân quyền: AdminUsers → Quản lý quyền của user khác. Xem cả ACTIVE/SCHEDULED/EXPIRED; cấp role, đổi thời hạn hoặc thu hồi với reason. Khoa/đợt chọn từ role-catalog thật, role offering phải đúng khoa, thời gian UI địa phương được gửi ISO timezone-aware. PATCH cần cả valid_from/valid_to (null để bỏ giới hạn). Scope/code cố định khi đổi hạn; cấp lại bằng quyết định khác nếu cần đổi scope. Stale409 cần tải lại/chọn sửa lại, không gửi lại revision cũ. Cập nhật thành công thu hồi session cũ, user phải login lại; notification được lưu thật.
- Mời tài khoản: Mời tài khoản mới → nhập email/username chính thức, xác nhận nguồn, chọn role/scope/time → reason. SMTP nhận và transaction commit mới báo thành công; user INVITED/password NULL đến khi accept-invitation. SV dùng import học vụ; DN qua partnership/member, không dùng form này. Không tự sửa role actor; ADMIN khác thực hiện khi cần. Phân quyền không tự tạo staff/student profile hoặc enrollment.
- API: GET /admin/role-catalog; GET/POST /admin/users/{user_id}/roles; PATCH/DELETE /admin/users/{user_id}/roles/{assignment_id}, body reason/expected_revision; /users/invite thêm valid_from/valid_to trong roles. ADMIN legacy có scope khoa/đợt bị403, cần dữ liệu quyền hợp lệ; không nới guard để đăng nhập quản trị. Concurrency test vẫn dùng DB audit riêng theo G33, không xóa lịch sử.

- Hồ sơ cán bộ: TrainingImport → Hồ sơ cán bộ → chọn khoa → tìm/chọn account từ API candidates phân trang. Account cần role TRAINING/FACULTY/ADVISOR/REVIEWER/PANEL đã cấp thực và còn hạn đúng khoa; nếu chưa có, mời/cấp quyền từ quản trị trước. Nhập mã/tên/chức danh/chuyên môn/giới hạn và xác nhận reason. Sửa giữ nguyên mã và khoa, gửi revision/reason. Giới hạn trống là NULL, 0 không đổi thành NULL hoặc default. API GET /academic/staff, GET /academic/staff/candidates, POST /academic/staff, PATCH /academic/staff/{user_id}. POST reason là trường mới bắt buộc; cập nhật caller cũ theo OpenAPI.

- Hồ sơ SV: TrainingImport → Hồ sơ và lời mời sinh viên; tìm mã/tên/email/lớp, lọc lớp/trạng thái tài khoản và phân trang thật. Đính chính họ tên cần reason + revision, không đổi mã SV/lớp/email/status hoặc tự kích hoạt tài khoản. Lời mời INVITED có thể gửi lại sau reload qua SMTP thật; chỉ báo thành công sau server xác nhận. Quyền danh tính cần TRAINING khoa/toàn trường, grant riêng offering không cấp quyền này. API GET /academic/students và PATCH /academic/students/{user_id} tương ứng.

- Catalog Phase2G: GET /academic/catalog và POST tạo mới trả thêm revision. Sửa bằng PATCH /academic/{faculties,programs,classes,terms}/{id}, gửi đầy đủ trường sửa + expected_revision + reason. Parent faculty/program không nhận qua edit. DELETE /academic/catalog/{kind}/{id} nhận JSON expected_revision/reason. UI cung cấp Sửa/Hủy sửa và modal xác nhận có lý do; lỗi stale409 cần tải lại/chọn Sửa lại. FK giữ danh mục đang được dùng; học kỳ có offering không cho sửa. Audit trước/sau và approval được giữ sau xóa.
- Kiểm concurrency catalog dùng DB datn_catalog_concurrency riêng trên cùng server test, tự tạo qua quyền user datn_test nếu chưa có. Hai kết nối thực cần commit để thấy nhau; lịch sử append-only được giữ, actor bị DISABLED/session revoked/roles removed sau test. Không dùng DB này làm app DB, không xóa lịch sử hoặc gọi nó là DB rỗng. DB datn_tests chính vẫn dùng rollback cho API/E2E. PG18 có một lần đổi tên DB datn_tests cũ sang DB concurrency để bảo toàn bằng chứng; datn_tests mới đã migrate và regression PASS.

- `python scripts/prepare_qa_env.py` sinh secret riêng vào tests/.runtime/qa.env (ignored), không in secret.
- `docker compose -p datn-qa --env-file tests/.runtime/qa.env -f compose.yaml -f compose.qa.yaml --profile dev up --build -d`.
- Tạo DB adoption test lần đầu: `docker exec datn-qa-db-1 createdb -U datn_test datn_adopt` (chỉ khi chưa có DB này).
- `backend/.venv/Scripts/python.exe -X utf8 scripts/run_qa_tests.py` chạy suite PG17, không in DSN/password.
- `backend/.venv/Scripts/python.exe -X utf8 scripts/check_qa_stack.py` chỉ khi QA không có dữ liệu nghiệp vụ: HTTP, marker DB/S3, restart, private bucket, Mailpit. Dọn đúng marker sau test; không down -v.
- Dừng stack bằng cùng compose command + `stop`, giữ volumes. MinIO build source pinned cần Go module download lần đầu; xem Dockerfile infra/minio và gap G22.
- Nếu `frontend/package-lock.json` đang được sửa và thiếu optional packages Linux, build thường có thể FAIL `npm ci` (không đổi thành npm install). `python scripts/prepare_frontend_qa_context.py` kiểm root dependencies và version/resolved/integrity mọi package còn lại so với lock đã commit rồi copy source hiện tại vào thư mục QA ignored, thay lock chỉ trong bản copy. Script từ chối nếu dependency đã đổi, không ghi đè lock người dùng. Build QA thêm `-f tests/.runtime/qa-frontend-context.yaml` sau compose.qa.yaml. Đây là kiểm tra mã nguồn với lock chuẩn; build trực tiếp working tree vẫn phải giải quyết lock thiếu trước khi deploy. Không stage thay đổi lock có sẵn của người dùng.
