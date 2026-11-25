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

## Xác minh, đối soát và vòng đời nguồn

Phase 6 đã gắn enqueue vào giao dịch nộp theo flag và allowlist QA. API hỗ trợ precheck, recheck, retry có phân quyền và đối soát cuối đợt. Bật thêm AI_REQUIRE_REVIEW_BEFORE_VERIFY để thử gate xác minh trong QA với payload expected_version_id, expected_report_id, expected_generation và expected_revisions. Mặc định flag này tắt.

Khoa theo dõi tác vụ lỗi, lý do thiếu dữ liệu và phiên bản kho trước khi recheck. API giữ cooldown 5 phút và giới hạn 50 phiên bản trên mỗi yêu cầu. Đối soát chạy sau hạn nộp. Nếu kho còn nguồn đang lập chỉ mục, kiểm tra trạng thái nguồn trước khi gửi lại.

Thu hồi nguồn trên màn hình Khoa để ẩn bằng chứng ở lần đọc tiếp theo và đưa dữ liệu phái sinh vào hàng đợi dọn dẹp. Kiểm tra report và bản xuất sau thu hồi trong cùng phạm vi. Dùng CLI dry-run với `--mode backfill` hoặc `--mode expire` để nhận số lượng dự kiến của đúng đợt QA. File học vụ vẫn thuộc kho file và vòng đời hồ sơ của DATN. [Lệnh và giới hạn QA Phase 3](test-evidence/phase-03.md).

## Phục hồi PostgreSQL và MinIO trên QA

Chạy từ root sau khi PostgreSQL và MinIO của project `datn-qa` sẵn sàng.

    $env:PYTHONPATH='backend'
    backend/.venv/Scripts/python.exe -X utf8 -m scripts.verify_ai_restore

Diễn tập tạo DB và bucket nguồn/đích mới cho fixture, áp Alembic head và phục hồi dữ liệu PostgreSQL cùng object MinIO. Khi đích vẫn offline, áp lại revoke phát sinh sau thời điểm backup, kiểm tra audit idempotent, catalog 57 bảng public, trạng thái nguồn và SHA-256 file. Script dọn đúng DB, bucket và object đã tạo. Với phục hồi thực tế, giữ dịch vụ đích cách ly cho đến khi đối chiếu đủ journal thu hồi và hết hạn, quyền học vụ, bản xuất và object tham chiếu theo chính sách đã phê duyệt.

## Benchmark QA và xử lý sự cố

Benchmark ở [bằng chứng Phase 8](test-evidence/phase-08.md) tạo riêng DB scratch và dùng đối tượng MinIO của lượt kiểm thử. Khi danh sách SHA-256 lớn vượt giới hạn biến môi trường Windows, đặt `AI_PARSER_QA_CHECKSUMS_FILE` cho tiến trình QA và để danh sách JSON rỗng. File cục bộ chứa một SHA-256 chữ thường mỗi dòng, tối đa 10.001 dòng. Cấu hình vẫn cần `AI_PARSER_QA_EXPIRES_AT` và gate nhận dạng database QA. Để flag OFF khi chuẩn bị điều tra.

Nếu report hoặc export còn hiển thị bằng chứng của nguồn đã thu hồi, dừng truy cập phân hệ, xác định phạm vi bằng ID tác vụ và audit, xác minh revision/snapshot và trạng thái nguồn, rồi kiểm thử lại quyền đọc và xuất trên QA trước khi mở lại. Khi cần hoàn tác mã Phase 8, giữ flag OFF và dùng Git revert commit checkpoint. Dùng các migration đã xác minh cho phục hồi schema.
