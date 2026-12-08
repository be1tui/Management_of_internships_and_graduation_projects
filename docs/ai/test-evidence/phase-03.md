# Phase 3 — PostgreSQL và vòng đời kho đối chiếu

## Kiểm tra bổ sung trước Phase 4

**PASS với quy trình phục hồi QA từ schema do Alembic dựng và archive data-only.** Chạy `$env:PYTHONPATH='backend'; backend/.venv/Scripts/python.exe -X utf8 -m scripts.verify_ai_restore` từ root, exit 0. PostgreSQL 17.12 trên datn-qa, database nguồn và đích mới đều có hậu tố `d85ac38b53`. Sau khi restore, Alembic upgrade head chạy lại và verify_schema nghiêm ngặt khớp chính xác cả catalog public. Bản sao chứa nguồn READY. Sổ thu hồi phát sinh sau thời điểm backup được áp lại hai lần trong transaction kiểm thử. Cuối lượt nguồn REVOKED, revision tăng đúng một lần, audit có một sự kiện và file học vụ vẫn READY.

Phép thử chỉ dùng dữ liệu SQL tự tạo và chạy trên DB scratch, không phục hồi MinIO hoặc dữ liệu thật. pg_restore data-only dùng disable-triggers trong transaction riêng của DB mới. Hai database scratch được giữ để kiểm tra lại. Quy trình phục hồi đầy đủ và sổ thu hồi vận hành vẫn thuộc gate Phase 8. Kết quả phục hồi cả DDL trực tiếp dưới đây được giữ làm bằng chứng về sai lệch biểu diễn.

**25/11/2026 · PARTIAL.** Migration, repository, hồi quy và CLI dry-run đạt trên Docker QA. Catalog của bản phục hồi qua pg_dump/pg_restore chỉ khớp sau chuẩn hóa cách PostgreSQL biểu diễn ép kiểu. Cổng verify_schema nghiêm ngặt vẫn từ chối bản phục hồi. Base 189c5105b677e8339923447faf266d27bc56bf36, branch feat/ai-plagiarism-detection.

## 1. Thay đổi

- Alembic 0002_ai_corpus thêm 14 bảng trong schema ai, cùng domain SHA-256, scope enum, trigger và index. DDL lịch sử và manifest 57 bảng public giữ nguyên. FK từ ai sang public dùng hành vi mặc định NO ACTION, tránh cascade làm mất hồ sơ. Các phụ thuộc public khi ai đã có dữ liệu cần chính sách retention trước khi vận hành với dữ liệu thật.
- Schema bao gồm target, nguồn, version index, chunk, revision theo scope, snapshot/membership, audit, job, quota/ledger và report/match/review. Các bảng queue và báo cáo chỉ được tạo cấu trúc ở Phase 3. Cơ chế claim, finalize và API theo các phase riêng. Không có pgvector.
- Repository nhận giao dịch từ caller, revalidate session, phạm vi khoa/đợt, quyền xử lý fixture và hạn. Khóa advisory theo khoa nối tiếp thao tác thay đổi kho và chụp snapshot trong giao dịch ngắn ở mức READ COMMITTED mặc định. Chụp hai revision và tập nguồn trong một câu lệnh, lọc chính bài và các bài cùng SV cùng đợt, loại tài liệu chưa index/thu hồi/hết hạn. Pending và failed được đếm riêng.
- Staging revision tách khỏi revision đang phục vụ. Khi công bố v2, v1 ngừng active trong cùng transaction. Re-index một tài liệu vẫn phục vụ revision cũ đến lúc publish. Một active mỗi assignment trong scope, không công bố PARTIAL. Thu hồi hoặc hết hạn làm snapshot mất hiệu lực. Snapshot lưu checksum và index revision để các phase sau đối chiếu. Audit ghi actor và mã lý do, không ghi nội dung file.
- CLI dry-run chỉ đọc và chỉ chấp nhận database datn_tests qua cổng QA. Chế độ backfill đếm bản VERIFIED hiện hành đủ điều kiện trong đợt. Chế độ expire liệt kê số nguồn hết hạn trong scope đợt đang chọn. CLI ghi kết quả tổng hợp, limit và có cờ truncated. Các tác vụ apply, purge và đối soát thuộc vòng đời worker sau này.
- Health readiness so revision hiện tại với head thực của mã migration. Lỗi cũ sẽ xảy ra ngay khi nâng cấp nếu dùng chuỗi 0001_baseline cố định. Kiểm thử xác nhận bản nâng cấp ready và revision cũ trả 503. Đây là thay đổi API hiện hữu duy nhất, envelope giữ contract hiện hành.

## 2. Kiểm thử thực tế

PowerShell, Python venv 3.12.10, Docker QA PostgreSQL 17.12, MinIO, ClamAV 1.5.4/28193. Các bản nộp, source, file và actor đều là fixture tự tạo. Hai test parser Docker dùng image QA Phase 2 đã build. DB QA main được migrate và giữ revision mới. Test rollback fixture, probe cuối đếm 0 tài liệu trong ai.documents. Bốn container QA được dừng sau khi chạy.

| Lệnh | Exit | Kết quả |
|---|---:|---|
| .venv/Scripts/python.exe -m alembic heads tại backend | 0 | Một head 0002_ai_corpus. |
| backend/.venv/Scripts/python.exe -X utf8 scripts/run_qa_tests.py tests/test_ai_corpus.py tests/test_foundation.py --tb=short -p no:cacheprovider | 1 rồi 0 | Lượt đầu 14 passed, 1 failed do hai thread dùng chung Alembic context proxy. Đổi test sang hai tiến trình Alembic độc lập như cách deploy, giữ advisory lock hiện hành. Lượt kế 17 passed. |
| Hồi quy QA đầy đủ trong phạm vi bên dưới | 0 | **62 passed**, 0 failed, 0 skipped, 1 cảnh báo TestClient, 31,11 giây. |
| backend/.venv/Scripts/python.exe -m ruff check --no-cache backend/app backend/tests backend/scripts/backfill_ai_corpus.py backend/alembic/versions/0002_ai_corpus.py | 0 | PASS. |
| npm.cmd run lint, npm.cmd run build, npm.cmd test tại frontend | 0 từng lệnh | Typecheck/build PASS, 8 passed. Build vẫn cảnh báo chunk lớn. |
| pg_dump -Fc datn_tests và pg_restore --exit-on-error vào datn_ai_phase3_restore | 0 | Khôi phục DB QA, revision 0002_ai_corpus, 14 bảng ai, 57 bảng nghiệp vụ public và 8 role. |
| So catalog restore bằng verify_schema và quy tắc chuẩn hóa trong scripts/verify_backup_restore.py | 0 cho phép đối chiếu chuẩn hóa | So nghiêm ngặt **FAIL** ở constraints/indexes. Sau chuẩn hóa cách biểu diễn cast như script hiện có, catalog public khớp đủ 57 bảng và 248 index. Danh sách bảng ai khớp. |

Lệnh regression từ root sau khi khởi động db/minio/clamav/mailpit của project datn-qa và kiểm chữ ký clamd:

    $env:DATN_AI_PARSER_QA='1'
    backend/.venv/Scripts/python.exe -X utf8 scripts/run_qa_tests.py tests/test_ai_corpus.py tests/test_ai_parser.py tests/test_ai_parser_qa.py tests/test_files.py tests/test_thesis_submissions_review.py tests/test_thesis_weekly.py tests/test_thesis_proposals.py tests/test_foundation.py --tb=short -p no:cacheprovider

CLI nhận TEST_DATABASE_URL QA từ môi trường của người vận hành. Từ backend, opt-in các biến QA checksum và expiry theo Phase 2 khi cần xem nguồn hợp lệ.

    .\.venv\Scripts\python.exe -m scripts.backfill_ai_corpus --offering-id <uuid-dot-qa> --limit 50 --dry-run

## 3. Gate và xử lý sai lệch

| Tiêu chí | Trạng thái | Bằng chứng |
|---|---|---|
| Nâng cấp database baseline, DB rỗng và adopt bản import có fixture | PASS | Migration trên datn_tests từ base, test từ schema rỗng và test adoption trong transaction riêng. Verify catalog public đạt ở các đường này. |
| Constraint, rollback, chạy lặp và tương thích DATN | PASS | Chặn checksum/owner sai và sửa target, kiểm quota, rollback source/audit, hai tiến trình Alembic độc lập, smoke EXPLAIN và kiểm readiness. |
| Staging, supersede, revision, snapshot, revoke, hết hạn và dry-run | PASS | Test dùng PostgreSQL thật; file nộp và seed upload/scan qua MinIO/ClamAV thật. Chứng minh trạng thái nguồn cũ giữ đến publish, snapshot stale và file học vụ còn READY sau revoke. |
| Backup/restore | PARTIAL | Restore kỹ thuật đạt. Verify nghiêm ngặt vẫn báo sai lệch biểu diễn cast. Chưa diễn tập phục hồi fixture đã revoke. |
| Benchmark, lịch worker và E2E AI | NOT RUN | EXPLAIN chỉ smoke test trên QA nhỏ. Đo chỉ mục và ứng viên khi có corpus ở Phase 4. |

**P1 — xác minh sau phục hồi.** pg_dump tạo lại một số expression CHECK và partial index với dạng ép kiểu khác. Script diễn tập có sẵn đã ghi nhận hiện tượng này qua chuẩn hóa khi so sánh. Trên datn_ai_phase3_restore, verify_schema nghiêm ngặt từ chối bản restore dù phép so chuẩn hóa đạt. Do đó Alembic chạy lại trên bản phục hồi này sẽ bị chặn. Giữ kiểm tra nghiêm ngặt và giữ DB QA phục hồi để tái hiện. Cần chốt phương án phục hồi cho kết quả catalog chính xác và kiểm nghiệm lại, gồm replay thu hồi khi có dữ liệu AI.

**P2 — concurrency và lưu giữ.** Phase 3 chứng minh transaction thay thế/thu hồi và chỉ mục trên fixture nhỏ. Race giữa NLP chạy lâu và revoke ngay trước finalize, retention job, quyền service account và ảnh hưởng của FK tới xóa dữ liệu thật cần các gate triển khai tiếp theo.

## 4. Git và điểm dừng

Checkpoint local chỉ chứa file Phase 3. Tra bằng git log -1 -- docs/ai/test-evidence/phase-03.md. Giữ .gitignore có sẵn ở working tree. Tắt flag để rollback vận hành. Downgrade migration tự xóa schema bị từ chối và đã được kiểm thử. Dừng sau Phase 3 và ghi nhận phần restore còn mở trước khi quyết định Phase 4.
