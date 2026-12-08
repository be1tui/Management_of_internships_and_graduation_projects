# Phase 6 — API nghiệp vụ và tích hợp nộp bài

**25/11/2026 · PASS trên QA bằng tài liệu tự tạo.** Nhánh feat/ai-plagiarism-detection, base 6d124fa8cf5216c31d348e1d5e1f75b6174a02cf. Phạm vi gồm API, giao dịch, RBAC, privacy/export, QA và tài liệu. Dữ liệu thật giữ ở OFF.

## 1. Thay đổi

- Alembic 0004_ai_api bổ sung bảng request idempotency, audit API, liên kết lịch bảo vệ–phiên bản, dấu đối soát theo hai revision, danh sách cleanup pending và bộ đếm operator retry. Schema public, DDL baseline và verify_schema giữ nguyên. Downgrade phá hủy dữ liệu bị từ chối.
- POST nộp chính thức kiểm flag và checksum được cấp phép trong QA. Sau insert version, enqueue cùng transaction với nộp và audit. File không nằm trong allowlist vẫn nộp theo quy trình cũ và có trạng thái POLICY_BLOCKED khi thử bật QA. Khi feature tắt, endpoint trả payload cũ. Nếu DB hoặc hàng đợi từ chối sau khi xác định đủ điều kiện enqueue, rollback toàn bộ lần nộp. Parser chạy sau commit.
- Precheck chỉ SV sở hữu assignment trong thời hạn. Replay giữ job, cap và quota theo Phase 5. API hỗ trợ poll, history, latest attempt và latest usable report, kết luận gắn report và phiên bản. Đối soát cuối đợt chỉ nhận version hiện hành, giới hạn 50 mỗi lượt, không enqueue lặp cùng bộ revision. Worker kiểm cặp revision đã lập lịch trước khi đối chiếu. Retry vận hành tối đa một lần với cùng job/generation sau lỗi tạm thời, phải còn đủ ủy quyền và chưa có report. Retry nháp không mở ở endpoint vận hành.
- API AI dùng ACL theo đúng phiên bản được giao của GVPB. Quyền bị thu hồi làm request mới bị từ chối. Khoa cần tạo binding lịch–phiên bản để PANEL nhận tóm tắt. TRAINING nhận thống kê theo đợt và suppression cho nhóm dưới 10 SV. ADMIN chỉ nhận metadata vận hành. ENTERPRISE không có quyền AI. Các response match chỉ chứa đoạn target, vị trí target và nhãn nguồn ẩn danh theo report. QA chưa cho phép đoạn nguyên văn nguồn.
- Verify gate mặc định OFF. Trong QA với gate bật, request VERIFIED phải khớp version/report/generation, hai revision và kết luận Khoa hiện hành. Snapshot stale, report partial hoặc thiếu conclusion chặn verify. Override vẫn tắt. Không dùng điểm lexical để tự quyết định học vụ.
- Xuất CSV UTF-8 BOM và PDF tiếng Việt, dùng chung projection với API. Export yêu cầu FACULTY trong scope và trả no-store. Giới hạn 100 đoạn đồng bộ, vượt giới hạn trả 409. Khi nguồn bị thu hồi hoặc hết hạn, không trả nhãn, đoạn khớp, điểm hay số liệu có thể suy ra nguồn. Việc cleanup vật lý được ghi vào ai.cleanup_pending để xử lý theo policy đã duyệt. File học vụ giữ vòng đời cũ.
- ReportLab 4.4.9 và charset-normalizer 3.5.3 được pin. Docker đóng gói fonts-dejavu-core 2.37-6. Metadata ReportLab ghi BSD. Gói font chứa giấy phép Bitstream Vera và GPL-2+ theo danh mục trong /usr/share/doc/fonts-dejavu-core/copyright. Font TrueType DejaVuSans.ttf kiểm trên Windows có SHA-256 ABDC775B21B1BC470D50C97E790D276F2054B7504E56E5BD3E64F48D68582322.

## 2. Kiểm thử thực tế

Windows, Python venv 3.12, PostgreSQL 17.12 trên datn-qa, MinIO, ClamAV, parser Docker thật. File, tài khoản và report đều là fixture. Hồi quy HTTP nghiệp vụ dùng FastAPI TestClient và DB/MinIO/ClamAV/parser thật. Stub lỗi QUEUE_LIMIT chỉ minh họa đường rollback khi chèn job và không tham gia các ca worker thành công. Probe OpenAPI và readiness dùng HTTP trên cổng loopback 18000 của API Docker.

| Phép kiểm | Exit | Kết quả |
|---|---:|---|
| Suite API ban đầu trên subset | 0 | 9 passed, 1 deselected khi chưa bật test parser/export. |
| Suite API lần đầu với parser/PDF | 1 | 9 passed, 1 failed ở fixture hội đồng. Trigger PostgreSQL yêu cầu assignment đủ điều kiện READY trước khi tạo lịch. Đã thêm bước GVHD cập nhật điều kiện qua API cũ, giữ nguyên trigger. |
| Hồi quy backend cùng stack QA | 0 | 89 passed, 0 failed, 0 skipped, 1 cảnh báo TestClient, 82,55 giây. |
| Chạy lại tests/test_ai_api.py sau khi bổ sung ca chéo SV và GVHD | 0 | 10 passed, 0 failed, 0 skipped, 1 cảnh báo TestClient, 13,12 giây. |
| Docker compose config --quiet và build/up API | 0 | API QA healthy. |
| Smoke HTTP đọc /openapi.json, /health/ready và route AI khi chưa đăng nhập | 0 | Có đủ 19 route master và route binding, ready 200, AI unauthenticated 401. |
| Dựng lại worker/parser Docker và chạy scripts/smoke_ai_worker_qa.py trong worker | 0 | Healthy trên revision 0004. Publish một index qua DB, MinIO, ClamAV và parser socket rồi rollback fixture. |
| Ruff, pip check, TypeScript, build và unit frontend | 0 từng lệnh | 8 test frontend đạt. Vite còn cảnh báo chunk như baseline. |

Lệnh hồi quy từ root trên datn-qa đang chạy với font QA lấy từ image API và parser image Phase 2:

    $env:DATN_AI_PARSER_QA='1'
    $env:AI_EXPORT_FONT_PATH=Join-Path (Get-Location).Path 'tests/.runtime/phase6-DejaVuSans.ttf'
    backend/.venv/Scripts/python.exe -X utf8 scripts/run_qa_tests.py tests/test_ai_api.py tests/test_ai_worker.py tests/test_ai_lexical.py tests/test_ai_corpus.py tests/test_ai_parser.py tests/test_ai_parser_qa.py tests/test_files.py tests/test_thesis_submissions_review.py tests/test_thesis_weekly.py tests/test_thesis_proposals.py tests/test_foundation.py --tb=short -p no:cacheprovider

Tái hiện lấy font cho host Windows từ image QA:

    $font = docker run --rm --network none datn-ai-api:phase6 base64 -w0 /usr/share/fonts/truetype/dejavu/DejaVuSans.ttf
    $path = Join-Path (Get-Location).Path 'tests/.runtime/phase6-DejaVuSans.ttf'
    [IO.File]::WriteAllBytes($path,[Convert]::FromBase64String($font))

Probe cuối bằng psql trên datn_tests trả PostgreSQL 17.12, revision 0004_ai_api, 20 bảng ai, 0 job và 0 report sau rollback. Lệnh stop API/worker rồi parser/DB/MinIO/ClamAV/Mailpit trả 0. Volume QA được giữ.

## 3. Gate, rủi ro và điểm dừng

| Tiêu chí | Bằng chứng | Trạng thái |
|---|---|---|
| Nộp version + job nguyên tử, flag OFF, worker ghi report và quota | Rollback enqueue lỗi, test auto/draft chạy worker, regression các phase cũ | PASS trên fixture QA |
| Phân quyền tám role theo assignment/version/session | Chủ sở hữu, GVHD, GVPB phiên bản được giao và hủy phân công, Khoa, PANEL qua binding, TRAINING, ADMIN, ENTERPRISE | PASS trên fixture QA |
| Review, verify, idempotency, recheck, đối soát và retry | Request trùng/khác payload, quota, cooldown, generation, trạng thái stale và gate bật/tắt | PASS trên fixture QA |
| Revoke và privacy/export | API match rỗng và report redacted sau revoke, CSV/PDF cùng quyền, PDF đọc lại Unicode, công thức CSV được prefix an toàn | PASS trên fixture QA |
| UI, browser E2E và UAT | Thuộc Phase 7/8 | NOT RUN |
| Cleanup phái sinh theo retention, đo hiệu năng end-to-end, production account/consent | Cần chính sách trường và gate Phase 8 | NOT RUN |

P1. Nguồn đã thu hồi được chặn ngay khi đọc/export, tiếp tục nằm trong bảng audit và cleanup_pending. Trường cần duyệt lịch purge để xóa artifact hết hạn. QA chưa mở văn bản nguồn kể cả với GVHD/Khoa, nên UI Phase 7 nhận nhãn nguồn ẩn danh và đoạn target.

P2. Thành viên PANEL chỉ thấy phần tóm tắt cho version đã gắn lịch. API mới của Khoa PUT /api/v1/ai/panel-bindings/{schedule_id} tạo binding có đối chiếu DDL. Màn hình gắn binding thuộc tích hợp frontend. Export đồng bộ giới hạn 100 match, đối soát chia batch 50 theo has_more, tránh trả dữ liệu thiếu âm thầm.

Checkpoint và hash tra bằng git log -1 -- docs/ai/test-evidence/phase-06.md. Thay đổi .gitignore của người dùng được giữ ngoài commit. Rollback vận hành bằng flag OFF, giữ dữ liệu audit. Dừng sau Phase 6.
