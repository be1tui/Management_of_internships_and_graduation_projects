# Bằng chứng Phase 0 — Repository Audit và Baseline

**25/11/2026 · PASS cho gate khảo sát.** Nhánh `feat/ai-plagiarism-detection`, base `ecf136b8564ab54b298d89359f882e4adc578e61`. Mục tiêu là xác minh baseline trước khi phát triển. Kết quả bên dưới thuộc source tại base. [Bản đồ tích hợp và rủi ro](../plagiarism-implementation-plan.md).

## 1. Phạm vi và Git ban đầu

Root xác minh bằng `git rev-parse --show-toplevel HEAD` là DATN. `git status --short --branch` ban đầu trả main...origin/main và một thay đổi chưa stage ở .gitignore (2 dòng thêm theo git diff --numstat). File master bị ignore bởi dòng 6. Không thấy AGENTS.md trong cây nguồn khảo sát. `git log -5 --oneline` cho các commit ecf136b, b4cd632, d420d24, e3f3bcd, 2747e23. Chưa có nhánh tính năng cùng tên. `git switch -c feat/ai-plagiarism-detection` lần đầu exit 1 do không ghi được ref trong sandbox, chạy lại có quyền ghi Git exit 0. Chỉ hai tài liệu trong docs/ai thuộc thay đổi Phase 0.

## 2. Các phép kiểm và kết quả

PowerShell trên Windows. Thư mục chạy là root trừ khi có ghi riêng. Dùng venv và node_modules có sẵn. QA runner của repository nạp riêng cấu hình ignored và xác nhận user/database QA, không in giá trị bí mật. DB QA ở loopback 55433, MinIO 19000, ClamAV 13310. Fixture tạo file PDF/DOCX và tài khoản test, thao tác API bằng FastAPI TestClient. DB fixture dùng transaction ngoài và savepoint rồi rollback, file fixture dọn object test nó ghi. Một số case cố ý thay cổng hoặc dependency để kiểm nhánh lỗi. Kiểm tra scanner/storage thành công dùng dịch vụ thật.

| Lệnh | Exit | Kết quả |
|---|---:|---|
| `python --version`, `node --version`, `npm.cmd --version` | 0 từng lệnh | Python 3.12.10, Node v24.22.1, npm 11.19.1. |
| `docker compose version` | 0 | Compose v5.7.0. |
| `docker version --format '{{.Client.Version}} {{.Server.Version}}'` | 1 rồi 0 | Engine pipe ban đầu chưa có. Sau docker desktop start, client/server 29.9.3. |
| `& 'C:/Program Files/PostgreSQL/18/bin/postgres.exe' --version` | 0 | Binary host 18.6. Chỉ QA PostgreSQL 17 được dùng cho suite. |
| `rg -ic '^CREATE TABLE' backend/alembic/baseline/DA.sql` | 0 | 57 bảng theo DDL. |
| `.\.venv\Scripts\python.exe -m alembic heads` (backend) | 0 | Một head 0001_baseline. |
| `.\.venv\Scripts\python.exe -m ruff check --no-cache app tests` (backend) | 0 | PASS, All checks passed. |
| `.\.venv\Scripts\python.exe -m pytest -q -rs tests/test_files.py tests/test_thesis_submissions_review.py tests/test_thesis_weekly.py tests/test_thesis_proposals.py --tb=no` (backend, chưa có TEST_DATABASE_URL) | 0 | 20 SKIPPED, 0 passed, 2 warnings. Fixture yêu cầu DB riêng. Đã chạy lại bằng QA runner bên dưới. |
| `npm.cmd run lint` (frontend) | 0 | PASS, script thực là tsc --noEmit. |
| `npm.cmd run build` (frontend) | 0 | PASS, Vite 8.3.8, 2.396 module. Cảnh báo chunk lớn hơn 500 kB; JS chính 1.386,78 kB trước gzip. |
| `npm.cmd test` (frontend) | 1 rồi 0 | Lượt sandbox lỗi uv_os_get_passwd ENOMEM trước test. Chạy lại cùng script ngoài sandbox: 8 passed, 0 failed, 0 skipped. Đây là unit business-rules. |
| `backend/.venv/Scripts/python.exe -X utf8 scripts/run_qa_tests.py tests/test_files.py tests/test_thesis_submissions_review.py tests/test_thesis_weekly.py tests/test_thesis_proposals.py --tb=no -p no:cacheprovider` | 1 | FAIL lượt QA đầu, 12 passed, 3 failed, 5 errors, 1 warning trong 12,62 giây. |
| `backend/.venv/Scripts/python.exe -X utf8 scripts/run_qa_tests.py tests/test_files.py tests/test_thesis_submissions_review.py tests/test_thesis_weekly.py tests/test_thesis_proposals.py tests/test_foundation.py --tb=line -p no:cacheprovider` | 0 | PASS lượt cuối, 32 passed, 0 failed/error/skip, 1 StarletteDeprecationWarning về httpx TestClient, 16,82 giây. Bao gồm cả 20 case lượt đầu. |
| `docker exec datn-qa-db-1 psql -X -U datn_test -d datn_tests -Atc "SELECT current_setting('server_version'), (SELECT version_num FROM alembic_version), (SELECT count(*) FROM pg_tables WHERE schemaname='public' AND tablename<>'alembic_version'), (SELECT count(*) FROM pg_indexes WHERE schemaname='public' AND tablename<>'alembic_version'), to_regnamespace('ai') IS NOT NULL"` | 0 | 17.12 (Debian 17.12-1.pgdg12+1), 0001_baseline, 57 bảng, 248 index, chưa có schema ai. |

### Chẩn đoán và tái hiện QA

1. Probe mặc định `docker compose ps --services --status running` không lấy được trạng thái vì thiếu biến cấu hình của Compose ứng dụng. Chuyển sang đúng project QA. `docker desktop start --timeout 90` exit 0. Dùng tiền tố `docker compose -p datn-qa --env-file tests/.runtime/qa.env -f compose.yaml -f compose.qa.yaml --profile dev` cho các lệnh dưới đây.
2. `ps -a --format '{{.Service}} {{.State}} {{.Health}}'` exit 0, cả tám container QA đang exited. `start db minio clamav mailpit` exit 0. Lượt pytest đầu chạy trong giai đoạn scanner khởi động. Lỗi setup ở ba test scan/file, luồng nộp cuối kỳ và báo cáo tuần; ba test fail ở ticket DOCX, checksum/download và đề xuất đề tài. Lần này dùng --tb=no nên chưa quy từng assertion riêng lẻ về một nguyên nhân duy nhất.
3. Probe VERSION của clamd trả 1.5.4/28186 ngày 17/11/2026, vượt giới hạn 72 giờ trong scanner.py. `docker exec datn-qa-clamav-1 freshclam --stdout` exit 1 vì FreshClam daemon giữ khóa log. Gửi USR1 cho tiến trình FreshClam QA. Log riêng updater xác nhận đã có bản 28193 trên đĩa và lần báo clamd đầu tiên chưa thấy socket. Gửi clamd RELOAD qua loopback 13310, nhận RELOADING. Nạp lại diễn ra bất đồng bộ. Probe VERSION cuối trả 1.5.4/28193 ngày 24/11/2026. Chạy lại nguyên nhóm và foundation như bảng trên; không chỉnh assertion, giới hạn chữ ký hay mã nguồn.
4. Khi tái hiện, đợi scanner trả PONG và VERSION còn hiệu lực trước khi chạy QA runner. Lệnh kiểm phiên bản đang phục vụ:

   ```powershell
   backend/.venv/Scripts/python.exe -c "import socket; s=socket.create_connection(('127.0.0.1',13310),5); s.sendall(b'zVERSION\0'); print(s.recv(256))"
   ```

5. `ps --format '{{.Service}} {{.State}} {{.Health}}'` exit 0, bốn dịch vụ đều running/healthy sau lượt đạt. `stop db minio clamav mailpit` exit 0. Sau khi xác minh 0 container đang chạy, `docker desktop stop` exit 0. Volume QA được giữ lại, chữ ký đã cập nhật. Các bài test dùng mã backend của checkout, không dùng image API cũ.

## 3. Nghiệm thu và giới hạn

| Tiêu chí | Bằng chứng | Trạng thái |
|---|---|---|
| Bản đồ source, API, PK/FK, transaction, quyền, màn hình và sai lệch | Kế hoạch Phase 0, tham chiếu trực tiếp tới file/hàm và DDL | PASS |
| Baseline vật lý public | PG17 catalog, test_foundation kiểm so manifest, DDL gốc byte-identical, roles, adoption, chạy upgrade lại và phát hiện drift trong transaction test | PASS |
| Regression có liên quan | 32 test backend, gồm nộp v1 → yêu cầu sửa → v2 → verify → chặn nộp lại, đánh giá, phân công GVPB, ACL, scan thật, file sai checksum; typecheck/build và 8 unit frontend | PASS |
| Quyền theo từng version của AI | Đã ghi chênh lệch predicate GVPB hiện tại. Suite hiện hành có case người chưa phân công bị từ chối, chưa chứng minh cô lập báo cáo AI theo version | NOT RUN |
| Full regression, browser E2E, backup/restore, UAT | Ngoài bộ baseline có mục tiêu của Phase 0. Chạy full suite trên môi trường QA đủ dependency bằng scripts/run_qa_tests.py; runner browser hiện có dùng đối số --browser. Luồng E2E AI và UAT thuộc các phase sau | NOT RUN |
| Benchmark NLP | Chưa có implementation, dataset revision, corpus hay máy chuẩn được duyệt. p50/p95/max, peak RAM, TP/FP/FN/TN và tỷ lệ đều chưa đo | NOT RUN |

## 4. Bàn giao

P1 cần xử lý trước khi mở quyền AI gồm phạm vi đúng version của GVPB, căn cứ sử dụng nguồn và việc Khoa xác minh đúng version/report đã xem. P2 gồm lệch MIME của slide, độ dài commit_sha, và điều kiện sẵn sàng scanner. Chi tiết tác động và đề nghị xử lý nằm trong kế hoạch. Commit tài liệu có thể tra bằng `git log -1 -- docs/ai/test-evidence/phase-00.md`. Hash được lấy sau khi commit và ghi trong báo cáo bàn giao. Chờ xác nhận trước Phase 1.
