# Phase 5 — Hàng đợi PostgreSQL và worker

**25/11/2026 · PASS trong phạm vi Phase 5 trên QA.** Nhánh feat/ai-plagiarism-detection, base b7c3236cade22743d9693c7101f5066a16f05a80. QA dùng tài liệu tự tạo. [Runbook worker QA](../runbook.md)

## 1. Đã triển khai

- Migration 0003_ai_worker bổ sung session và authz version đã ủy quyền, thời hạn dependency, tiến độ và heartbeat DB trong schema ai. DDL lịch sử và verify_schema giữ nguyên. Repository kiểm quyền actor hiện hành, loại file, phạm vi và checksum khi xử lý và trước finalize.
- Producer và worker dùng key theo actor/hành động, replay cùng payload, 409-equivalent domain error khi payload khác, generation tăng theo target trong phạm vi khóa. Queue giới hạn 200 pending/running toàn cục, 100 mỗi khoa, 50 mỗi actor và 50 request mới mỗi phút mỗi actor. Bản chính thức có priority cao hơn draft. Một check có thể đợi đúng job index của target.
- PostgreSQL claim bằng FOR UPDATE SKIP LOCKED. Lease 60 giây, heartbeat 10 giây, fencing theo token và đồng hồ DB. Retry transient tối đa ba claim với backoff và jitter. Dependency lỗi hoặc hoàn thành quá hạn 10 phút chặn check. Hủy và hoàn lượt được xử lý trong transaction.
- Worker đọc bytes qua file service, kiểm SHA-256 và dùng ClamAV thật trước khi parser chạy. Index công bố trong cùng transaction với terminal status. Check giữ snapshot, truy hồi PostgreSQL, căn chỉnh ngoài transaction rồi xác minh snapshot lại trước khi ghi report, match, status và quota. Kho rỗng tạo PARTIAL, lexical null, hoàn lượt. Draft không được index vào kho.
- Compose profile ai-qa có worker non-root và parser chạy offline. Hai bên giao tiếp bằng Unix socket trên volume riêng. Parser kiểm mạng và cgroup, giới hạn CPU/timeout/temp. Worker có healthcheck, log stage và số liệu queue/index/snapshot. Profile mặc định ngoài vòng khởi động DATN, flag mặc định OFF. API học vụ và luồng nộp vẫn theo code hiện tại.

## 2. Kiểm thử

Windows host, Python venv 3.12, Docker Desktop Engine, PostgreSQL 17.12, MinIO, ClamAV 1.5.4/28193. Regression đi qua FastAPI TestClient, PostgreSQL, MinIO, ClamAV và parser Docker thật. Test giữ quyền trên scope QA, dùng rollback và dọn object test. Ca hai kết nối dùng database scratch do test tạo và giữ lại riêng, chứa fixture tổng hợp.

| Lệnh hoặc phép thử | Exit | Kết quả |
|---|---:|---|
| docker compose với datn-qa và profile ai-qa config --quiet | 0 | Cú pháp hợp lệ. |
| Compose up -d --build ... lần đầu | 1 | YAML flow list đã tách giá trị tmpfs ở các dấu phẩy, gây mount target nodev sai. Đã quote toàn phần tử. |
| Compose up ... --wait ai-parser ai-worker | 0 | Cả parser offline và worker tới healthy sau khi build. |
| Probe SocketParser từ container worker | 1 rồi 0 | Lượt đầu assertion đếm fixture nhầm 8 từ. Đối chiếu thủ công và chạy lại thành công, COMPLETE với 7 token. |
| Smoke backend/scripts/smoke_ai_worker_qa.py trong worker container | 0 | Claim và công bố một index qua PostgreSQL, upload MinIO, ClamAV và parser Unix socket thật. Rollback DB và dọn object vừa tạo. |
| Regression worker lần đầu | 1 | 2 passed, 1 failed. Test hết lease đã chạm cả job QUEUED, constraint PostgreSQL chặn đúng. Sửa câu lệnh test chỉ cập nhật job đang RUNNING. |
| Regression worker mở rộng | 0 | 4 passed. Thêm claim qua hai kết nối và reaper sau restart. |
| Regression backend mở rộng trước khi sửa harness savepoint | 1 | 77 passed, 2 failed. Savepoint test tạo trễ nên worker session ghi ngoài savepoint dự định. Test downgrade còn regex cũ. Kích hoạt savepoint trước khi worker join và kiểm đúng guard migration mới. |
| Regression backend cuối | 0 | 79 passed, 0 failed, 0 skipped, một cảnh báo TestClient, 70,89 giây. |
| Ruff, npm.cmd run lint, npm.cmd run build, npm.cmd test | 0 từng lệnh | 8 test frontend đạt. Build còn cảnh báo chunk lớn ở baseline. |
| .venv/Scripts/python.exe -m alembic heads tại backend | 0 | 0003_ai_worker (head). |
| docker exec -e AI_PLAGIARISM_ENABLED=true datn-qa-ai-worker-1 python -m app.modules.ai.worker --health | 0 | Probe kiểm heartbeat DB, revision và kết nối Unix socket. Flag chỉ bật trong tiến trình probe. |

Lệnh QA gần nhất từ root:

    $env:DATN_AI_PARSER_QA='1'
    backend/.venv/Scripts/python.exe -X utf8 scripts/run_qa_tests.py tests/test_ai_worker.py tests/test_ai_lexical.py tests/test_ai_corpus.py tests/test_ai_parser.py tests/test_ai_parser_qa.py tests/test_files.py tests/test_thesis_submissions_review.py tests/test_thesis_weekly.py tests/test_thesis_proposals.py tests/test_foundation.py --tb=short -p no:cacheprovider

Probe PostgreSQL sau smoke và regression trả 17.12, head 0003_ai_worker, 0 job và 0 report trong datn_tests. Log queue_health có queue depth và số nguồn lỗi bằng 0. Đây là probe vận hành của worker idle. Sau đó dừng worker trước parser, rồi dừng DB/MinIO/ClamAV/Mailpit. Cả hai lệnh stop trả 0, volume QA được giữ.

## 3. Gate và giới hạn

| Tiêu chí | Trạng thái |
|---|---|
| Claim đồng thời, timeout, heartbeat, retry, mất lease, fencing và restart | PASS trong QA. Test hai kết nối giữ lock trên job đầu để chứng minh job kế được claim độc lập. |
| Tích hợp scan, MinIO, PostgreSQL và parser, xử lý draft/index/check | PASS trong QA. Smoke Compose dùng Unix socket. Suite worker dùng parser Docker QA để kiểm report chính thức, draft, exact và kho rỗng. |
| Giao dịch ghi report/matches và hoàn lượt, snapshot revoke, dependency lỗi/hết hạn | PASS trong QA. Kiểm rollback, terminal/refund và nguồn thu hồi trước finalize. |
| Enqueue cùng giao dịch nộp, command vận hành retry/reconcile, API theo role | NOT RUN, thuộc Phase 6. |
| Full backup/restore dữ liệu và storage, benchmark worker, browser E2E và UAT | NOT RUN, thuộc gate sau. |

P2. Worker dùng database user và access key storage của stack QA, tách khỏi token chạy API. Trước production cần cấp service account theo quyền tối thiểu. Lease và hạn revoke dùng DB clock. Bộ parser và worker có giới hạn container độc lập. Peak worker end-to-end và tổng tài nguyên hai container cần đo ở Phase 8. Tổ chức enqueue và hủy theo role thực tế sẽ kiểm thêm ở Phase 6.

P2. Job chạy với session được lưu lúc enqueue. Khi phiên hết hạn hoặc bị thu hồi trước finalize, kết quả bị từ chối và quota draft được hoàn khi kết thúc lỗi. Chỉ dùng mô hình này trong QA đến khi chính sách ủy quyền xử lý bất đồng bộ được chốt cho dữ liệu thật.

## 4. Git và dừng phase

Chỉ commit thay đổi Phase 5, giữ .gitignore của người dùng. Hash tra bằng git log -1 -- docs/ai/test-evidence/phase-05.md. Rollback vận hành bằng flag OFF và dừng worker trước parser. Dừng sau Phase 5. Tiếp tục Phase 6 khi có xác nhận.
