# Kết quả kiểm thử thực tế

Ngày 14/11/2026; Windows, Python 3.12.10, Node 24.22.1.

| Lệnh | Kết quả | Phạm vi |
|---|---|---|
| python scripts/audit_repository.py | PASS | Assert 50 trang, 89 API, 57 bảng; đọc 100 source |
| npm.cmd run lint (frontend) | PASS | TypeScript baseline |
| npm.cmd run build (frontend) | PASS | Vite baseline, warning bundle >500kB |
| npm.cmd test (frontend) | FAIL môi trường | tsx uv_os_get_passwd ENOMEM; chưa chạy testcase |
| docker info | BLOCKED | docker_engine pipe không có; không được coi Compose runtime PASS |
| pip install backend[test] trong sandbox | FAIL môi trường | Network WinError10013; đã yêu cầu escalation tải dependencies |

Chưa chạy migration/API/E2E ở thời điểm commit kiểm kê. Xem các cập nhật tiếp theo bên dưới.

## Phase 1 — baseline và lõi

- `pip install -e backend[test]`: PASS sau escalation mạng. Binding Argon2 26.2 bị Windows Application Control chặn; pin 21.2.0 và chạy lại thành công.
- Cluster PostgreSQL18 riêng user datn_test, loopback:55432; không kết nối sửa DB thật :5432.
- `TEST_DATABASE_URL=.../datn_tests; .venv/Scripts/python.exe -X utf8 -m pytest -q`: **12 passed** (1.48s). Một warning deprecation Starlette/httpx.
- Các ca: liveness/404/request ID, validation config/page, fresh baseline đủ 57 bảng/8 role/không nghiệp vụ, SQL source identical, ORM 57 models, drift cột/trigger/default, repeat migration, adoption giữ dữ liệu rồi rollback, readiness không xanh giả khi storage thiếu.
- `ruff check backend`: PASS; `docker compose -f compose.yaml config --quiet` và compose dev: PASS (credential tổng hợp chỉ để parse config, không dùng runtime).
- Docker build/start/restart/PG17/MinIO/upload/SMTP/Playwright/backup restore: **NOT_RUN**, daemon không có. Không suy ra runtime PASS từ compose config.

## Phase 2A — xác thực và hồ sơ thật

- Lần đầu auth suite: 4 FAIL/23 PASS; đã sửa cookie expires từ timezone PG sang UTC và bind SQL nullable purpose có CAST. Không bỏ test hay constraint.
- Lần cuối `.venv/Scripts/python.exe -X utf8 -m pytest -q`: **30 passed**, 5.06s, một Starlette/httpx warning.
- Bao phủ login/me/DB hash/log out tức thì, CSRF và origin, refresh rotation/reuse revoke family, lockout, unknown/invited error giống nhau, whitelist profile/settings, change password revoke all, session cross-owner 404, role validity/authz_version, admin lock/revoke/audit, bootstrap first-only, không echo password, SMTP TCP thật/reset single-use/invite activation/email-change, invite SMTP failure rollback, notifications owner scope/idempotent read.
- `npm.cmd test --prefix frontend` ngoài restricted sandbox: **8 PASS**. Các test tính điểm/lịch hiện là frontend unit tests, chưa thay thế nghiệm thu dịch vụ điểm/lịch backend.
- `npm.cmd run lint`, `npm.cmd run build`: **PASS** sau nối auth; UI CSS hash giữ nguyên, bundle giảm vì không import mocks. Vẫn warning chunk >500kB.
- `backend/.venv/Scripts/python.exe -X utf8 scripts/run_auth_e2e.py`: **PASS** trên Edge headless; API thật :8001, Vite :3001, PostgreSQL test :55432. Test code xác nhận HTTP login/me/refresh, browser profile save/reload, HttpOnly/Strict cookie, không token trong storage, không JS errors; Python xác minh phone trong PostgreSQL. Outer transaction rollback toàn bộ users/session/audit sau test.
- Chưa E2E đủ 8 role, Docker runtime, MinIO file thật hoặc toàn V1. SMTP chỉ được kiểm trong test TCP riêng; không gửi tới người thật.

## Phase 2B — học vụ và import thật

- Lần đầu: 3 FAIL/35 PASS; nguyên nhân bind status PostgreSQL bị suy ra text/varchar ở hai biểu thức khác nhau và error details có UUID chưa encode. Đã sửa bind effective/source riêng và jsonable_encoder; không nới SQL hoặc bỏ test.
- Lần cuối `.venv/Scripts/python.exe -X utf8 -m pytest -q`: **46 passed**, 13.30s, một warning Starlette/httpx. Có 16 ca mới cho học vụ và parser sau 30 ca Phase 2A.
- Kiểm: CRUD tạo catalog/profiles, JOIN labels, policy Decimal/version/FROZEN, offering state/expected-status, scope 2 khoa, eligibility/override/reason/audit, preview không ghi, payload tamper/stale decision, CSV quoted name/BOM, XLSX thật, formula/numeric identifiers/ZIP bomb/encoding/size/row limits, DB eligibility trigger/partial unique, retry offering giữ user/history và deadline.
- `npm.cmd run lint --prefix frontend`, `npm.cmd run build --prefix frontend`: **PASS** sau nối 4 form training. CSS asset hash giữ nguyên (`index-DmzBrfoH.css`), vẫn warning chunk >500kB.
- `scripts/run_auth_e2e.py`: **PASS** Edge thật với auth smoke và academic smoke. Tạo đợt trên UI, chọn khoa/học kỳ từ DB, OPEN, policy ACTIVE, offering ACTIVE, eligibility PREVIEW/COMMIT API, CSV PREVIEW/COMMIT qua form. Kiểm PostgreSQL có 1 enrollment ACTIVE/1 policy ACTIVE rồi rollback toàn bộ. XLSX được test API/parser; chưa test upload XLSX qua browser.
- Coverage tĩnh hiện tại: **30/92** request FE có method/path backend, 62 còn thiếu; không coi route tồn tại là nghiệp vụ PASS. Xem docs/api/coverage.md.
- Docker/PG17/MinIO/scanner/backup restore/toàn bộ workflow còn NOT_RUN/TODO. Không có email gửi tới người thật hoặc user test ghi vào app DB.

## Kiểm tra dọn fixture cuối phiên

- Read-only catalog + count trên datn_tests riêng :55432: **PASS**, schema verified, 56 bảng business/auth đều 0 dòng, roles 8 dòng.
- Đã dừng riêng cluster tests/.runtime/pgdata bằng pg_ctl fast/wait; không xóa volume/data, không dừng PostgreSQL host :5432.

## Phiên tiếp theo — Docker runtime PostgreSQL17/MinIO

- docker info PASS Engine 29.9.3 sau escalation; docker ps ban đầu rỗng. QA dùng project/volumes/cổng riêng.
- Build đầu FAIL: MinIO Docker Hub pull denied, Quay 401. Build source official RELEASE.2025-10-15T17-29-55Z thành công.
- Up đầu FAIL: init_storage ModuleNotFoundError và migration mismatch PG17/PG18 contype=n. Sửa PYTHONPATH và canonical NOT NULL (vẫn kiểm attnotnull); không bỏ constraint/trigger.
- Web unhealthy do wget localhost/IPv6; đổi 127.0.0.1, toàn stack healthy.
- pytest tests/test_foundation.py -q: **12 PASS PG18** (1.29s); run_qa_tests.py tests/test_foundation.py: **12 PASS PG17** (0.94s), gồm adoption giữ dữ liệu và drift.
- check_qa_stack.py **PASS**: readiness, proxy401, SPA, private bucket, restart db/minio/api/web giữ marker DB và checksum bytes, SMTP app→Mailpit. Đã dọn đúng marker và xác nhận 56 bảng rỗng/8 roles.
- Backup/restore, file/scanner và full V1 chưa nghiệm thu. Kết quả trên là QA cục bộ, không phải deploy production.

## Phase 2C — tài khoản chính thức CSV/XLSX

- `pytest -q` PG18: **56 PASS**, 21.14s; `run_qa_tests.py` PG17 Docker: **56 PASS**, 21.92s. Một warning Starlette/httpx vẫn còn, không tắt test.
- 10 ca mới: preview không ghi/mail, import INVITED không password/eligibility/enrollment, explicit SMTP+activation, exact reimport giữ status, lỗi dòng/email/username/duplicates, source confirmation, actor/scope/tamper, không lộ identity khác khoa, stale preview, DB constraint chặn dòng cuối rollback toàn file, CSV/XLSX bytes/mã 0 đầu, lỗi SMTP không báo sent, STUDENT bị 403/format422.
- `run_auth_e2e.py`: **PASS** Edge/Vite/FastAPI/PG18 + SMTP receiver TCP thật; auth, ghi danh cũ vẫn PASS, bulk UI buộc xác nhận nguồn, preview email lỗi, upload CSV bytes, commit1/invitations_sent0, explicit gửi mail1. Python kiểm DB INVITED/NULL password/00077 và không tự ghi danh; mọi fixture rollback.
- `npm.cmd test --prefix frontend`: **8 PASS**; lint/build PASS, CSS hash không đổi; bundle warning >500kB vẫn có. Ruff PASS.
- New API OpenAPI/coverage cập nhật 33/95 declared; 62 missing. Không gọi kết quả coverage là nghiệm thu nghiệp vụ.
- Chưa E2E bulk XLSX qua browser, concurrency nhiều connection, bulk staff, toàn 8 role hoặc Phase3–6.

## Phase 2D — server pagination admin và regression

- `pytest -q` PG18: **60 PASS** (23.29s); `run_qa_tests.py` PG17 Docker: **60 PASS** (25.90s), một warning Starlette/httpx.
- 4 test mới: 31 records vượt default25, các trang không lặp/mất và tổng đúng, status/role search chỉ role hiệu lực, sort stable/descending, literal %/underscore, sort SQL/invalid status/page422, audit paging/tìm người/entity/action và RBAC403.
- `run_qa_tests.py --browser`: **PASS** Edge, PostgreSQL17 thật trong Docker; auth/ghi danh/bulk regression và admin pagination smoke. Tạo 31 fixture user + 4 user từ các smoke trước, page2 request thật page_size10, search pager_26 ở ngoài tập trang đầu, status INVITED, sort/resetpage; audit31records/paging/search/sort. CSV download chỉ chứa trang hiện tại, tên file -trang-1.csv. Mọi fixture rollback.
- Lint/build Windows PASS, Ruff PASS. index.css/AppShell/router SHA **UNCHANGED**; asset CSS sinh tự động đổi hash nhẹ do class extraction, không redesign CSS source.
- Warning bundle >500kB và Starlette/httpx còn tồn tại. Export toàn bộ dữ liệu và các bảng nghiệp vụ khác chưa nghiệm thu.
- Docker QA bản mới rebuild + `check_qa_stack.py` chạy lại PASS, marker DB/object đã dọn. Kiểm tra cuối PG18 schema/count PASS: 56 bảng ngoài roles rỗng, roles 8. Đã stop project QA (giữ volumes) và riêng cluster test :55432; không tác động PostgreSQL host :5432.

## Phase 2E — eligibility qua API và giao diện

- 5 testcase mới PASS: CSV/XLSX preview/commit thật không ghi trước commit, audit/approval/reviewer, OVERRIDDEN có reason và ghi danh sau duyệt, stale review 409, import rút quyết định ACTIVE bị chặn từ preview, lỗi header/status/reason/formula/size và atomic file có mã chưa tồn tại, 28 quyết định/phân trang/filter/sort/literal search/RBAC404/403, không lộ hồ sơ khác khoa, đợt CLOSED không cho review.
- Full regression PG18 **65 PASS** (24.79s), PG17 Docker **65 PASS** (26.54s). Regression trung gian có 5 lỗi setup fixture do Ruff xóa import được dùng bằng cơ chế pytest; đã sửa đăng ký fixture và chạy lại đủ suite. Không bỏ testcase.
- `run_qa_tests.py --browser` PASS: Edge/Vite/FastAPI → PG17. Auth/bulk SV/admin regression và academic flow từ tạo offering/policy đến upload CSV eligibility, lỗi mã UNKNOWN, PENDING → OVERRIDDEN qua modal, filter rỗng và enrollment ACTIVE qua UI. Python kiểm DB; toàn fixture rollback.
- 8 TS PASS, lint/build/Ruff PASS. CSS asset vẫn index-DcZYCec2.css; chunk >500kB và Starlette/httpx deprecation còn tồn tại. XLSX API PASS, browser XLSX/concurrency nhiều connection chưa test.

## Phase 2F — danh mục từ database rỗng

- `run_qa_tests.py --browser` PASS PG17 với catalog-smoke mới: empty state bốn bảng, tạo khoa/chương trình/lớp/học kỳ bằng API từ UI, duplicate faculty 409 hiển thị lỗi và giữ form, reload thấy dữ liệu. Runner bỏ seed 4 bảng; Python kiểm count mỗi bảng=1 trước luồng mở đợt/policy/eligibility/enrollment và bulk/admin regression. Tất cả rollback sau test.
- Lint/typecheck/build/Ruff PASS. Lần đầu TS inference mutation và E2E locator label có dấu required chưa đúng; đã sửa return async/accessible label và chạy lại browser đạt, không báo PASS cho lần lỗi. CSS asset index-DcZYCec2.css không đổi; bundle >500kB còn warning.
- Không đổi backend/DDL ở lát cắt 2F, dùng lại 65 pytest PASS trên PG17/PG18 của 2E. Chưa E2E catalog với từng scope role; API scope có test_academic.py trước đó. Sửa/xóa danh mục/UI hồ sơ chưa triển khai.
- Docker build working tree **FAIL** npm ci do lock người dùng đã thiếu native optional packages từ trước phiên. Đối chiếu version/source/integrity giữ nguyên với lock HEAD, tạo QA context riêng (không đổi file người dùng), build/up **PASS**; Linux lint/build PASS, JS/CSS asset khớp host. Lần tạo context trong restricted token có Access denied ở Dockerfile; chạy tạo context bằng cùng quyền Docker đã thành công.
- `check_qa_stack.py` bản mới PASS PG17: canonical schema/readiness/SPA/API proxy401/private bucket/restart persistence/SMTP Mailpit; dọn marker. Check PG18 cuối phiên PASS schema/56 bảng rỗng/8 roles. Đây là QA code+lock đã commit, chưa nghiệm thu build trực tiếp working tree/production.

## Phase 2G — catalog edit/delete/concurrency

- 7 test mới; full suite **72 PASS PG18** (31.71s), **72 PASS PG17** (34.36s). CRUD 4 loại danh mục, hash snapshot/stale409, audit before/after/reason, FK giữ records, term đang dùng, scope404/403 và extra parent422. Hai connection/actor thật tranh cùng revision: đúng một commit, một409, đúng một audit.
- Lần concurrency đầu FAIL vì fixture ACTIVE thiếu password, rồi ImportError tên hàm hash, rồi cleanup bị append-only trigger chặn. Không nới constraint hoặc bỏ testcase. Đã chuyển sang DB datn_catalog_concurrency riêng; fixture dùng Argon2id, role/session thật. Giữ audit, disable actors/revoke sessions/remove roles trong finally. PG18 DB test cũ được đổi tên giữ bằng chứng; datn_tests tạo mới và chạy lại đủ suite PASS. Không DROP/TRUNCATE/tắt trigger; không xóa lịch sử để báo sạch giả.
- Edge PG17 PASS các smoke hiện có và catalog edit/reason/delete-unused/delete-used409. Fixture E2E rollback trong DB chính. 8 TS, lint/build/Ruff PASS; CSS hash không đổi. Linux build API/web bằng QA context PASS. Chưa test concurrency auth/import hoặc mọi role trên browser.
- Probe runtime đầu (up + check_qa_stack) bị chặn trước thực thi vì automatic approval review không hoàn tất do usage limit. Sau khi tiếp tục và xét duyệt hoạt động lại: up và check_qa_stack bản 2G **PASS** readiness/SPA/proxy/private S3/DB+object restart persistence/SMTP/cleanup. Commit 2G `da62911`.

## Phase 2H — student profiles và lời mời đã lưu

- **75 PASS PG18** (42.67s), **75 PASS PG17** (35.53s), gồm 3 test mới: đính chính tên/revision/audit/identity không đổi, 28 profiles/paging/search/filter/allowlist/no auth secrets, quyền khoa/offering/ADMIN/STUDENT và reject identity/blank/reason422. DB chính dùng outer rollback, concurrency evidence ở DB riêng như 2G.
- Edge PG17 tất cả 6 smoke PASS (auth/catalog/academic/bulk/profile/admin). Profile smoke tìm mã00077 từ server, filter INVITED, sửa tên qua ApprovalModal, reload đọc lại PostgreSQL, gửi lại lời mời bằng ID đã lưu. Runner kiểm tên DB và SMTP receiver nhận tổng2thư; không dùng fixture SMTP giả hoặc gửi người thật. Không tạo thêm enrollment từ sửa tên.
- Lint/build/Ruff PASS; API/web Docker build QA context PASS, CSS hash không đổi. 8 TS đã PASS trong phiên. Chưa E2E mọi profile/role hoặc chuyển lớp/khoa/hồ sơ cán bộ, chưa concurrency auth/import. Không suy nghiệm thu V1 từ OpenAPI coverage.
- Probe runtime mới bản 2H PASS readiness/SPA/proxy/private S3/restart persistence/SMTP Mailpit/cleanup. Main datn_tests PG18 56 bảng rỗng/roles8/schema PASS; PG17 main sạch trong probe. Cả hai DB concurrency giữ audit nhưng không còn actor active, session chưa revoke hoặc role grant. Đã stop QA project và test PG18, giữ volumes/data.

## Phase 2I — staff profiles

- **84 PASS PG18** (48.97s), **84 PASS PG17** (62.29s), thêm9ca. Kiểm tạo/sửa/revision/audit/approval, role chưa đến hạn/hết hạn/sai khoa/offering khác khoa, INVITED giữ nguyên không activate, disabled/student-only không đủ điều kiện, candidate stale trước create, duplicate409, immutable parent422, 27 candidates/profiles với count/paging/search/sort/0 khác NULL và quyền offering-only/ADMIN.
- **7 smoke Edge PG17 PASS**: auth/catalog/academic/bulk/student-profile/staff-profile/admin. Staff chọn account thật có TRAINING, create000GV, lưu lý do, sửa expertise/max_supervisions0, reload thấy DB giữ đúng; không tạo user hoặc gửi thư từ staff profile, SMTP vẫn2thư của luồng sinh viên. Toàn fixture DB chính rollback.
- Lần E2E đầu FAIL do option STAFF chưa nối đúng, lần tiếp theo test reload+goto hủy auth refresh; đã sửa menu và test một reload chờ boot, giữ nguyên security/reuse detection rồi chạy lại đủ smoke PASS. Không coi thử lỗi là nghiệm thu; rapid reload/auth concurrency vẫn chưa được nghiệm thu đầy đủ.
- 8 TS PASS, lint/build/Ruff PASS, Linux Docker API/web build QA context PASS. CSS hash không đổi. Contract POST staff giờ bắt buộc reason, test cũ đã cập nhật nguồn chính thức và được chạy regression, không bỏ test.
- Runtime probe mới 2I PASS health/SPA/proxy/private bucket/restart DB+S3 persistence/SMTP và marker cleanup. Main datn_tests PG18 schema/56 bảng rỗng/roles8 PASS; PG17 main sạch. Hai DB concurrency không còn actor active/session chưa revoke/role grants, giữ audit append-only. Đã stop project QA và riêng PG18 test, không xóa volume/data hoặc thay host :5432.

## Phase 2J — role lifecycle/invite/notifications

- **90 PASS PG18** (53.25s), **90 PASS PG17** (75.50s), thêm6ca. Kiểm stale revision/role states/date aware/duplicate/cross-user ID, old JWT401/authz/session revoke tức thì, audit+approval+notification, self-role409, ENTERPRISEworkflow, scoped ADMIN403, profile STUDENT/khoa/offering/disabled và invite SMTP/INVITED/password NULL.
- Race hai ADMIN/connection thật dùng cùng revision: 1commit/1STALE_ROLES, 1notification, target không còn session chưa revoke; DB concurrency riêng giữ append-only audit, finally disable actors/revoke sessions/remove role grants.
- **9 Edge smoke PG17 PASS**, gồm invite → faculty role → offering grant → API update thật/refetch lúc editor mở → stale409 → period SCHEDULED → revoke. SMTP receiver thực nhận tổng3thư. Lấy token email cục bộ, accept invitation qua HTTP, user mới login đúng faculty, UI thấy/đọc4 thông báo và Python kiểm read_at DB. Không mock route/response. Fixture main rollback.
- 8 TS PASS, lint/build/Ruff PASS; Linux API/web build QA context PASS; CSS asset index-DcZYCec2.css không đổi. Test trung gian .invalid bị EmailStr chặn đã sửa dữ liệu fixture, giữ validation. Chưa nghiệm thu mọi auth form/8role/multi-tab/rapid reload/ADMIN cùng hết hạn hoặc full V1.
- Runtime probe mới 2J PASS DB schema/health/SPA/proxy401/private bucket/restart/persistence/SMTP và marker cleanup. Datn_tests chính PG18 56 bảng rỗng/roles8, PG17 main sạch; concurrency DB hai server giữ audit nhưng tất cả actor disabled/session revoked/role grants0. Đã stop project QA và riêng cluster PG18 test, giữ data/volumes.

## Phase 3A — file bytes, ClamAV và CV

- **109 pytest PASS PG17** (65.74s), **109 PASS PG18** (58.77s) ở mã cuối; thêm19 ca file/CV. MinIO/ClamAV thật: bytes/hash/private bucket/ticket/content chính xác, owner/ADMIN không bypass, revoked/expired/tampered ticket, EICAR ZIP BLOCKED, scanner không kết nối FAILED rồi retry thật READY, storage mất kết nối không tạo file row, mất object/sai hash FAILED, MIME/header giả/path traversal/ZIP ratio/PDF mã hóa+JavaScript/giới hạn CV. CV version tăng/metadata JOIN/idempotent/reload/foreign file/unready/spoof payload/missing profile được kiểm thực.
- **10 Edge smoke PG17 PASS**, gồm9 regression cũ và student-cvs: kích hoạt SV từ token SMTP thực → login → multipart PDF → READY/scanned_at → lưu v1 → reload DB → download bytes bằng bản gốc → preview PDF bằng blob lấy từ server. Không route mock; DB rollback và xóa exact object. SMTP vẫn3 thư, activation CV không sinh thư giả.
- **8 TS PASS**, TypeScript lint/build/Ruff PASS. Linux Docker API/web build với QA context PASS; CSS index-DcZYCec2.css giữ nguyên. ClamAV1.5.4 pinned digest, `clamconf -n` xác nhận giới hạn/AlertEncrypted/AlertExceedsMax; Linux API scan PDF qua internal scanner có daily signature còn hạn trước/sau restart PASS.
- Probe mới PASS schema/HTTP readiness/SPA/proxy401/private S3/DB+object restart persistence/SMTP Mailpit; invalid content ticket401 và marker ticket không có trong API/Nginx logs. PG17/18 main 56 bảng business/auth rỗng + roles8; test bucket không còn object. Concurrency DB giữ audit append-only, mọi actor disabled/session revoked/roles0.
- Trung gian: ca logout lấy ticket từ phiên cũ nhưng logout phiên mới nên assertion sai, đã lấy ticket đúng phiên; CV fixture dùng DTO thiếu username đã sửa fixture; `PdfWriter.add_js` đã bị bỏ trong pypdf7, đổi fixture sang `add_open_action(JavaScript(...))`. Chỉ mã cuối mới được báo109PASS; không nới validation. Node tsx trong sandbox gặp uv_os_get_passwd/ENOMEM, chạy native Node ngoài sandbox PASS8; npm.ps1 bị ExecutionPolicy nên dùng trực tiếp node scripts.
- Coverage62/121 declared,59 thiếu, không phải nghiệm thu V1. Còn cảnh báo bundle>500kB/Starlette-httpx và lock người dùng thiếu optional Linux. File ACL hiện chỉ owner; chưa nghiệm thu DN/GVHD/hội đồng, mọi form tài liệu, race file/CV bằng connection độc lập, browser DOCX/file lớn, retention/backup/restore. Xem phase3-files.md và progress.

## Phase 3B — hồ sơ DN tự tìm, giấy tiếp nhận và quyết định Khoa

- **125 PASS PG17 (91.13s),125 PASS PG18 (77.11s)** ở suite cuối. 16 ca mới: enrollment/eligibility thực, consent strict/version, giả student_id/tên file422, giấy tiếp nhận owner/READY/giới hạn, khoa/offering/role validity, ticket scope được kiểm lại khi đọc, VERIFYING trước kết luận, reason/revision/stale, APPROVED mới tạo đúng1placement EXTERNAL, approval/audit/notification atomically, không member/account/partnership, CHANGES_REQUESTED→hồ sơ mới giữ lịch sử cũ, REJECTED→đề nghị mới, tax reuse không ghi đè identity, placement trùng409, DATE theo lịch Việt Nam.
- **11 Edge smoke PASS**: thêm external-company-smoke vào10 smoke trước. SV kích hoạt SMTP, được cấp enrollment qua API eligibility/enrollment import thật → chọn đợt → upload PDF→file_id READY→consent→submit→reload; Khoa đúng offering login→download so đúng bytes→START_VERIFYING với reason→APPROVE với reason; Python xác nhận1ACTIVE EXTERNAL placement và0member/partnership DN, SMTP vẫn3thư. DB outer rollback và dọn exact object test. Browser chưa kiểm trọn resubmission/reject/concurrency, các ca đó có API tests.
- 8TS/lint/build/Ruff PASS; Docker Linux API/web build QA context PASS, CSS hash không đổi. Biên ngày đã sửa sang Asia/Ho_Chi_Minh; fixture end_at phải giữ enrollment_deadline≤end_at, không nới CHECK. Fixture cleanup giờ ghi nhận actual writes và dọn key kể cả transaction aborted; hai PDF bị sót lúc thử lỗi đã kiểm timestamp/size/SHA rồi dọn đúngkey, bucket test cuối rỗng. PG18 main sạch/schema/roles8, cả2DB concurrency giữ audit nhưng actors disabled/session revoked/role grants0.
- E2E thử lỗi gồm Session test dùng cạnh tranh ngoài mutex và locator `.last()` đổi sang drawer sau khi modal biến mất. Đã serialize fixture mới và định danh đúng modal quyết định; không sửa security/DTO để lách test. Các lần lỗi không tính PASS. Coverage66/122 declared,56thiếu; không nghiệm thu V1. Vẫn còn bundle>500kB/Starlette warning/lock working tree thiếu optional Linux, không stage lock người dùng.
- Probe cuối3B PASS Linux scanner trước/sau restart, DB17 main sạch56 bảng/roles8, readiness/SPA/proxy401/private S3/restart persistence/SMTP Mailpit và ticket bị loại khỏi log. QA và PG18 test đã dừng, giữ data/volumes. Không có kết luận full V1 hoặc race nghiệp vụ độc lập đã đạt.

## Phase 3C — hồ sơ cuối kỳ EXTERNAL và xác minh tài liệu

- **139 PASS PG17 (107.26s),139 PASS PG18 (141.88s)**,14ca mới test_internship_submissions.py. Nộp báo cáo/phiếu/minh chứng thực từ MinIO/ClamAV, VERSION1→CHANGES_REQUESTED→VERSION2 và đúng evaluation theo từng version; NULL official score/0 tự khai, không sinh grade; lỗi payload/URL/thiếu chứng cứ không tạo partial rows; owner/scope/khoa/role expire/ticket; stale/reason/file mất READY rồi scan retry thật; deadline; VERIFIED terminal; paging27 lịch sử placements; official company score/approved TT0 không lộ SV trước PUBLISHED.
- **12 Edge smoke PASS**:11luồng trước và internship-submission-smoke. Student chọn placement đã approved, upload3PDF/file_id READY, chọn loại minh chứng, khai0 → v1 SUBMITTED/PENDING/scoreNULL → Khoa tải so exactbytes/yêu cầu nộp lại có reason → SVv2 không khai điểm → Khoa VERIFIED tài liệu có reason. SV reload thấyv2/v1vàphiếu cũ, form nộp biến mất. Python assert2submission đúng trạng thái,2evaluationPENDING/NULL,0internship_grade/0final_grade,SMTP3thư; outer rollback và xóa exact object keys.
- 8TS/lint/build/Ruff PASS. Linux API/web build QA context PASS, CSS hash index-DcZYCec2.css không đổi; TypeScript kiểm lại sau thêm loại minh chứng từng file, browser PASS đúng flow này. Test SQL official marks chỉ là fixture cho kiểm chống lộ điểm, không coi là API chấm TT/công bố đã triển khai.
- Coverage71/124 declared,53thiếu; TC12 vẫn IN_PROGRESS vì partner/phiếu xác minh/chấm TT và race độc lập chưa đạt. Scope enterprise placements403, submitPARTNER409; UI Khoa không còn prefill8.5 hoặc toast chốt TT từ verify hồ sơ. Còn bundle/Starlette warning và lock người dùng thiếu optional Linux G31, giữ nguyên lock. Chưa nghiệm thu Phase3/4/V1.
- Phiên15/11 tiếp tục sau auto-review usage limit, không thay code nghiệp vụ3C: probe Linux scanner trước/sau restart/schema/readiness/SPA/proxy/private S3/persistence/SMTP/ticket log PASS mới; main PG17/18 sạch56bảng/roles8, bucket test rỗng, DB concurrency giữ audit/actors disabled/sessions revoked/roles0. Ruff/diff PASS; không lấy probe cũ làm kết quả mới, không chạy lại139pytest vì chưa có thay đổi nghiệp vụ.

## Phase 4A — đối chiếu nguồn phiếu DN, không phê duyệt TT

- **152pytest PASS PG17(130.10s),152PASS PG18(150.19s)**,13ca mới và13Edge smoke PASS (12regression+company-verification-smoke). Kiểm score chính thức7.25 khác tự khai0.00,0 hợp lệ, bounds/nonfinite/precision/name/reason, scope/stale/READY, CHANGES_REQUESTED đồng thời mở report và nộp version mới, nguồn điểm đã dùng không thay đổi. Fixture calculated-grade chỉ kiểm guard, không là API chấm/khóa đã triển khai.
- Edge Khoa mở phiếu v2 từ3C: ô điểm không mặc định, nhập0/signer/reason→VERIFIED, actualAPI replay snapshot cũ409, reload không nút ghi đè; Phê duyệt TT vẫn disabled. SV đọc DTO scoreNULL/TTnull, không sinh grade/final_grade. Toàn fixture main rollback và dọn exactobject, SMTP vẫn3thư.
- 8TS/lint/build/Ruff và Linux API/web QA-context build PASS, CSS hash không đổi. Lần thử CASE timestamp bị PostgreSQL AmbiguousParameter(text/varchar), đã sửa bằng bind datetime và chạy lại; không dùng kết quả149PASS/3FAIL làm nghiệm thu. CHANGES_REQUESTED không có verified_at/verified_by, audit/approval vẫn ghi reviewer/căn cứ. Coverage72/124 declared,52thiếu; warning bundle/Starlette và user lock thiếu optional Linux chưa đổi. Chưa nghiệm thu TC11/12 hoặc full V1.
- Probe4A mới PASS Linux scanner/restart/readiness/schema/SPA/proxy/privateS3/persistence/SMTP/logticket; main PG17/18 sạch56bảng/roles8, bucket test rỗng, concurrency DB giữ audit và actors disabled/session revoked/roles0. Đã stop riêng QA/PG18test, giữ data/volumes, không đổi host5432.

## Phase 4B — điểm TT APPROVED nội bộ từ nguồn VERIFIED

- **165 pytest PASS PG17 (205.64s),165 PASS PG18 (199.82s)**. Thêm13ca: approval, điểm0, validation, self/scope/policy CAS, policy thiếu/chưa hiệu lực, source stale/unverified/MinIO mất bytes503; snapshot nguồn/policy/actor/date/reason, duplicate409, history không đổi khi policy đổi, không tạo final_grade/công bố. PG18 targeted history/name JOIN PASS (4.18s) sau bổ sung projection read.
- Race test_grade_approval_concurrency.py dùng hai connection/session/actor Faculty thực cùng snapshot, chỉ1APPROVED/1audit/1notification và[201,409]. Archive riêng giữ evidence, disable actors/revoke sessions/remove grants; file metadata DELETED trước fixture S3 cleanup. Lỗi fixture FK eligibility đã sửa thứ tự NULL→enrollment→link như API import, không nới schema/trigger. Không gọi archive là DB rỗng hoặc dùng cùng connection làm race giả. PG17 kiểm lại race sau chuẩn hóa mã fixture PASS (2.53s).
- **14 Edge smoke PASS**: GradeApproval nối sau13luồng trước, ô TT trống→nhập0/reason với policyv1/reportv2→APPROVED→actual duplicate409→reload history; source/actor/date/score0 được giữ, không ô ghi đè. SV DTO TTnull/official DNnull, grade history403. Python assert1grade/1approval event/0final_grade, placement ACTIVE, SMTP3thư. Fixture main rollback và xóa exact keys.
- 8TS/lint/build/Ruff và Docker Linux API/web QA-context build PASS; CSS hash giữ nguyên. Coverage74/126 declared,52thiếu. UC16 vẫn IN_PROGRESS vì PARTNER/rubric/correction/publication còn thiếu; APPROVED nội bộ không là PUBLISHED. Warning bundle/Starlette và user lock optional Linux G31 giữ nguyên.
- Probe4B PASS schema/readiness/SPA/proxy401/privateS3/restart persistence/SMTP/Linux scanner trước-sau restart và ticket không vào log. Sau targeted race cuối, PG17 main sạch56 bảng/roles8 và bucket test rỗng; PG18 main sạch, archive giữ evidence/actors disabled/session revoked/roles0. Dừng riêng QA và PG18test, giữ data/volumes, không thay host5432.

## Phase 4B follow-on — đính chính điểm TT APPROVED trước final grade

- `backend/.venv/Scripts/python.exe scripts/run_qa_tests.py tests/test_internship_grade_approval.py tests/test_grade_approval_concurrency.py`: **16 passed, 1 warning, 40.34s** trên PostgreSQL 17 QA. Hai kết nối/actor tranh cùng revision: đúng một correction commit, một stale 409; audit/approval/history và notification chỉ có một kết quả correction.
- Bao phủ sửa điểm 8.25→9.00 sau đổi policy vẫn giữ policy snapshot cũ, rồi đính chính tiếp thành version kế tiếp; mọi bản cũ giữ score/source và thành `SUPERSEDED`, chỉ còn một bản APPROVED. Score lặp, stale, invalid, thiếu grade, actor sai scope/tự chấm và final grade CALCULATED bị chặn. Không tạo `final_grades`; điểm vẫn ẩn khỏi DTO SV.
- `backend/.venv/Scripts/python.exe -m ruff check` trên 5 file backend thay đổi: **PASS**. Một warning hiện hữu: Starlette deprecates `httpx` integration; frontend/build/Edge không thuộc lát cắt này.

## Phase 4B follow-on — nộp phúc khảo final grade

- `backend/.venv/Scripts/python.exe -X utf8 scripts/run_qa_tests.py tests/test_academic.py tests/test_grade_appeals.py tests/test_internship_grade_approval.py`: **37 passed, 1 warning, 46.97s** trên PostgreSQL 17 QA. Ruff targeted, `git diff --check`, OpenAPI route + grade_type schema: PASS.
- Test gồm submit đúng owner/bản hiện tại PUBLISHED/trong hạn cho INTERNSHIP/THESIS/FINAL, reason validation, invalid/missing/expired policy window, chưa PUBLISHED/bản cũ, duplicate theo thành phần và audit event liên kết grade version. Không test hoặc triển khai resolve phúc khảo, tạo grade-change request hay phiên bản final grade.
- Policy window lấy từ `grading_policies.policy_json.appeal_window_days` và được lưu cùng policy snapshot; không đặt mặc định cho policy cũ, thiếu cấu hình thì từ chối. Không đổi SQL schema; form UI và frontend sources chưa được đưa vào lát cắt/commit. Warning còn lại là Starlette/httpx deprecation.

## Phase 4B follow-on — sinh viên xem điểm đã công bố

- `backend/.venv/Scripts/python.exe -X utf8 scripts/run_qa_tests.py tests/test_grade_appeals.py`: **13 passed, 1 warning, 20.39s** trên PostgreSQL 17 QA. GET test kiểm tra STUDENT đúng chủ, TRAINING bị 403, chỉ current/history PUBLISHED, ẩn version CALCULATED, điểm/ngưỡng trên điểm hiển thị đã làm tròn, appeal, snapshot sai và trường hợp không có điểm.
- Ruff targeted **PASS**; OpenAPI được sinh lại từ app. Pylance source/router không có diagnostics; test file còn cảnh báo fixture động `school_fixture` (đã có từ trước). Warning runtime hiện hữu: Starlette deprecates tích hợp `httpx`.
- Không chạy frontend build do không sửa frontend. Đây chưa phải nghiệm thu browser/E2E hoặc toàn bộ UC-31.

## Phiên hoàn thiện toàn hệ thống V1.2 (15/11/2026)

- `backend\.venv\Scripts\python.exe scripts\run_qa_tests.py`: **206 passed** trong 226.70s trên PostgreSQL 17 Docker (`datn-qa`), giữ 1 cảnh báo Starlette/httpx deprecation.
- `backend\.venv\Scripts\python.exe scripts\run_qa_tests.py --browser`: **PASS** trên Edge headless + PostgreSQL 17 (`datn-qa`), kiểm lưu profile qua trình duyệt trong outer transaction rollback, không chạm DB production.
- `npm.cmd test --prefix frontend`: **8 passed**; `npm.cmd run lint --prefix frontend`: **PASS**; `npm.cmd run build --prefix frontend`: **PASS** (vẫn có cảnh báo chunk >500kB).
- `backend\.venv\Scripts\python.exe -m ruff check .` (trong `backend`): **All checks passed!**
- `$env:PYTHONPATH='backend'; backend\.venv\Scripts\python.exe -X utf8 scripts\verify_backup_restore.py`: **PASS** (`pg_dump -Fc` -> `pg_restore` sang DB tạm `datn_restore_check`, đối chiếu đủ 57 bảng, constraints/indexes/triggers/functions/extensions/policies và 8 roles, sau đó dọn DB tạm và file dump).
- `$env:PYTHONPATH='backend'; backend\.venv\Scripts\python.exe -X utf8 scripts\check_qa_stack.py`: **PASS** toàn stack `datn-qa` (`datn-qa-db`, `datn-qa-minio`, `datn-qa-clamav`, `datn-qa-api`, `datn-qa-web`, `datn-qa-mailpit`): canonical schema PG17, HTTP readiness, SPA fallback, proxy `/api/v1` 401, MinIO private bucket, ClamAV Linux API với signature mới trước/sau restart, DB/S3 persistence qua restart, SMTP thật tới Mailpit, ticket không lọt vào log API/Nginx.
- Coverage API: `docs/api/coverage.md` đạt `125/126` endpoint frontend khai báo (chỉ bỏ có chủ đích `PATCH /student-cvs/{cvId}/default` theo quyết định G46). Các UC/TC trong `docs/testing/acceptance-matrix.md` đã được cập nhật phản ánh đầy đủ `BACKEND_PASS` và `IN_PROGRESS` (chỉ còn các kịch bản browser E2E chi tiết cho một số vai trò phụ chưa click qua Edge).
