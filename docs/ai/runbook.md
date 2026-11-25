# Vận hành worker kiểm tra tương đồng trên QA

Quy trình này dùng project Docker datn-qa, database datn_tests và tài liệu tự tạo. Worker và parser thuộc profile ai-qa. Flag mặc định false. Dữ liệu thật cần căn cứ xử lý và phê duyệt riêng của trường.

## Khởi động và kiểm tra

Từ root trên PowerShell, dùng cấu hình QA đã chuẩn bị từ Phase 0. Dùng config --quiet để kiểm cú pháp.

    $qa = @('-p','datn-qa','--env-file','tests/.runtime/qa.env','-f','compose.yaml','-f','compose.qa.yaml','--profile','dev','--profile','ai-qa')
    docker compose @qa config --quiet
    docker compose @qa up --build -d --wait ai-worker
    docker compose @qa ps --format '{{.Service}} {{.State}} {{.Health}}'

Migration phải tới Alembic head, MinIO private bucket phải tồn tại và ClamAV phải có chữ ký trong giới hạn của file service. Parser chạy non-root, chỉ đọc root filesystem, không kết nối mạng, có Unix socket qua volume riêng. Worker có quyền kết nối DB, MinIO và ClamAV QA. Docker socket và token API học vụ không dùng cho worker này.

Smoke test tạo một tài liệu trong container worker, quét/lưu qua dịch vụ thật, claim và publish bằng parser qua socket, rollback DB và dọn đúng object vừa tạo. Chạy khi queue QA đang rỗng.

    Get-Content -Raw -Encoding utf8 backend/scripts/smoke_ai_worker_qa.py | docker exec -i datn-qa-ai-worker-1 python -X utf8 -

## Theo dõi và phục hồi

- Worker ghi JSON theo stage, có job ID, mã kết quả, thời gian và coverage. Event queue_health ghi số queued, thời gian chờ lâu nhất, số nguồn pending/lỗi, số report với revision đã đổi hoặc snapshot hết hạn và peak RSS của process worker.
- Claim cấp lease 60 giây theo đồng hồ PostgreSQL. Heartbeat cập nhật mỗi 10 giây. Worker hết lease mất quyền finalize. Reaper xử lý từng job, requeue với backoff và jitter khi còn lượt. Cấu hình hiện tại tối đa 3 claim. Dependency bị lỗi hoặc không hoàn thành trong 10 phút đưa job chờ sang FAILED.
- Nếu parser hoặc ClamAV lỗi, kiểm health và phiên bản chữ ký trước. Nếu một job ở RUNNING và service đã chết, khởi động lại worker QA để reaper phục hồi. Không sửa token lease hoặc trạng thái job bằng SQL thao tác thông thường.
- Worker xử lý job đang chạy khi nhận tín hiệu dừng. Dừng worker trước parser để giữ kết nối đến khi job hoàn tất. Nếu thời gian ân hạn hết, PostgreSQL vẫn dùng lease để phục hồi.

    docker compose @qa stop ai-worker
    docker compose @qa stop ai-parser

Trong vận hành QA, thay đổi flag/allowlist có hiệu lực khi tiến trình worker được cấu hình lại. Giữ flag OFF để ngừng claim mới. Báo cáo và audit đã commit được giữ theo policy. Migration Phase 5 từ chối downgrade phá hủy. Quy trình phục hồi catalog QA dùng schema Alembic và data-only. [Bằng chứng phục hồi Phase 3](test-evidence/phase-03.md)

## Phạm vi tiếp theo

Phase 6 đã gắn enqueue vào giao dịch nộp theo flag và allowlist QA. API hỗ trợ precheck, recheck, retry có phân quyền và đối soát cuối đợt. Bật thêm AI_REQUIRE_REVIEW_BEFORE_VERIFY để thử gate xác minh trong QA với payload expected_version_id, expected_report_id, expected_generation và expected_revisions. Mặc định flag này tắt. Health và smoke test chưa thay thế nghiệm thu backup/restore cả storage, UAT hoặc benchmark end-to-end Phase 8.
