# Phase 3A — file thật và phiên bản CV

Tiếp tục từ `5d8c6bd`, không chạy lại các script kết nối frontend cũ. Đây là lát cắt file/CV của Phase 3, chưa nghiệm thu toàn Phase 3 hoặc V1.

Cập nhật tiếp theo: [Phase3B giấy tiếp nhận và hồ sơ DN tự tìm](phase3b-external.md) đã mở thêm quyền đọc exact evidence file cho FACULTY đúng khoa/offering; các mô tả owner-only bên dưới ghi nhận phạm vi của commit3A, không phải quyền mới cho mọi file.

## Contract đã triển khai

| API | Hành vi |
|---|---|
| POST /api/v1/files/upload | multipart `file` bytes + `category`, trả metadata cùng trạng thái thực; không nhận JSON metadata thay bytes |
| GET /api/v1/files | Phân trang metadata của chính chủ, không trả object_key |
| GET /api/v1/files/{id} | Metadata của chính chủ; file người khác trả 404, ADMIN không bypass |
| POST /api/v1/files/{id}/scan | Quét lại FAILED/QUARANTINED; SCANNING đang chạy trả 409; BLOCKED/DELETED không được giải chặn bằng retry |
| GET /api/v1/files/{id}/download | Chỉ READY + scanned_at; cấp ticket HS256 60 giây, ràng buộc file/checksum/user/session/authz_version/audience |
| GET /api/v1/files/{id}/content?ticket=… | Kiểm chữ ký/hạn/session còn sống/owner/trạng thái và SHA256 bytes trước khi trả nội dung; session bị revoke hoặc authz đổi chặn ngay |
| GET /api/v1/student-cvs | STUDENT có hồ sơ chính thức, JOIN file để lấy tên/size/MIME/trạng thái thật, version giảm dần |
| POST /api/v1/student-cvs | Chỉ `{file_id}`, chính chủ READY PDF/DOCX ≤10 MiB; khóa profile để đánh version; cùng file trả lại CV đã lưu, không tạo phiên bản trùng do retry |

SQL giữ nguyên `DA.sql`: không thêm `is_default`, không thêm cột category; category được lưu trong audit upload. `student_cvs.visibility=PRIVATE`. API không nhận tên/size/make_default giả làm thông tin file. Chưa có CV Builder, xóa CV hoặc quyền đọc CV ứng tuyển của DN trong lát cắt này.

## Kiểm tra và lưu trữ

- CV 10 MiB PDF/DOCX; TOPIC_DOCX 20 MiB DOCX; COMPANY_FORM 15 MiB PDF/DOCX/PNG/JPEG; REPORT 30 MiB PDF/DOCX; WEEKLY_EVIDENCE 30 MiB PDF/DOCX/PNG/JPEG/ZIP; AVATAR 5 MiB PNG/JPEG/WebP. Nginx chặn request >32 MiB, backend đọc tối đa 30 MiB+1 rồi kiểm giới hạn riêng; dùng MiB theo bytes thực, không tin size client.
- Kiểm tên/extension kép nguy hiểm/control characters, MIME khai báo và parser nội dung. PDF có cấu trúc hợp lệ, không mã hóa/JavaScript/launch/embedded/XFA; DOCX phải có Content_Types/document XML hợp lệ, không macro/embedded/ActiveX/nguồn ngoài hoặc field DDE/INCLUDE/LINK/MACROBUTTON; hình ảnh verify+decode với giới hạn pixel. ZIP không extract ra filesystem, chặn path traversal/encryption/symlink/duplicate, kiểm CRC từng entry, ≤1000 entry/100 MiB bung nén/tỉ lệ100. Không coi header hoặc MIME client là bằng chứng đủ.
- Bytes vào private MinIO với key do server tạo, SHA256/size/MIME/owner được ghi trong `files`; QUARANTINED → SCANNING → READY chỉ khi ClamAV trả đúng `stream: OK`. FOUND → BLOCKED; không đọc được storage/scanner/chữ ký quá cũ hoặc scan không kết thúc → FAILED, không có ticket tải. Scan retry giữ nguyên id/object. Kết quả lượt quét cũ không ghi đè lượt thay thế.
- Scanner dùng TCP INSTREAM thực, kiểm VERSION và tuổi daily signature ≤72 giờ (chấp nhận lệch đồng hồ tương lai tối đa1 giờ), không dùng mock fallback. Compose pin image ClamAV1.5.4 theo digest, volume chữ ký, freshclam12 lần/ngày, healthcheck; giới hạn stream32 MiB/file32 MiB/scan100 MiB/1000 files/recursion16, AlertExceedsMax/AlertEncrypted bật. Production không publish port3310; QA chỉ loopback13310. API chờ scanner healthy lúc startup. `/health/ready` vẫn mô tả DB/schema/storage; sức khỏe scanner được kiểm riêng và upload luôn fail closed nếu scanner hỏng sau startup.
- Signed URL trỏ content API cùng origin, không đưa S3 credentials/object key hoặc hostname Docker cho browser. Content no-store/nosniff, CSP sandbox, tên Unicode Content-Disposition encode; inline chỉ PDF/hình, DOCX/ZIP attachment. Nginx access log chỉ method/status/size/time, lỗi đường dẫn files không ghi query; Uvicorn không access log, middleware không log path/query/token.
- Khi tải mà bytes mất/khác hash, đánh FAILED và ghi audit, chặn các lần tiếp theo. Quét không phát hiện virus không phải cam kết an toàn tuyệt đối; không hiển thị quảng cáo “đã quét an toàn” ở UI.

## Frontend và kiểm thử

Giữ layout/routes/CSS/UI kit. Dropzone gửi FormData thực với progress bytes; đến100% vẫn chờ quét, chỉ đưa READY vào form. FAILED có nút quét lại; BLOCKED không được chọn làm hồ sơ. Không preview bytes local chưa kiểm. FilePreview lấy bytes từ API bằng ticket mới, tạo blob từ bytes server để xem PDF/hình hoặc tải; bỏ tài liệu text giả và thông báo xác thực giả. Component cũ thiếu file_id bị khóa xem/tải đến khi workflow tương ứng được nối thật. CV dùng file_id, reload từ DB, có lỗi/loading/empty thật, không nút mặc định không tồn tại SQL.

Nguồn frontend gốc còn untracked: thay đổi phiên này được lưu `docs/changes/phase3a-frontend.patch` + SHA baseline trước sửa; module `features/files/api.ts` mới được track trực tiếp. Nginx đã tracked nên commit diff trực tiếp. Không apply patch lại lên source đã sửa.

Test API thực nằm ở `backend/tests/test_files.py`, `test_student_cvs.py`; Edge `tests/e2e/student-cvs-smoke.mjs`. Fixture chỉ dùng DB datn_test riêng, bucket datn-file-tests riêng; rollback DB và xóa từng key test, không xóa bucket/volume/lịch sử audit append-only. EICAR là chữ ký kiểm antivirus vô hại trong ZIP, không dùng malware thật. Kết quả chạy cụ thể xem test-results/progress.

## Phần tiếp theo bắt buộc

ACL DN chỉ CV đơn ứng tuyển thuộc tin DN mình/consent/partnership còn hạn; GVHD/hội đồng theo phân công và offering; file external evidence, đề tài DOCX, báo cáo/phiếu/biên bản đều phải file_id. Cần kiểm race scan/retry/CV bằng connection độc lập, scanner dừng giữa request/chữ ký cũ/giới hạn lồng archive ở runtime, browser DOCX và file lớn, retention/quota/garbage collection và backup/restore nhất quán DB/S3. Hiện chưa có job tự retry/cleanup object mồ côi; upload thành công storage nhưng request mất mạng cần tra GET /files để tìm trạng thái trước khi gửi lại. Không công bố đã hoàn tất Phase 3.

## Nguồn kỹ thuật

[ClamAV Docker chính thức](https://docs.clamav.net/manual/Installing/Docker.html) mô tả image/cập nhật chữ ký và tài nguyên (tối thiểu3 GiB RAM, nên có4 GiB). [INSTREAM protocol](https://docs.clamav.net/manual/Usage/ClamdProtocol.html) xác định frame length network endian, kết thúc zero và phản hồi scanner. [Release1.5.4](https://github.com/Cisco-Talos/clamav/releases/tag/clamav-1.5.4), [pypdf7.1.0](https://pypi.org/project/pypdf/7.1.0/), [Pillow13.0.0](https://pypi.org/project/pillow/13.0.0/). Đã kiểm tra entrypoint `/init` của image thật hỗ trợ CLAMD_CONF_* và `clamconf -n` xác nhận các giới hạn có hiệu lực.
