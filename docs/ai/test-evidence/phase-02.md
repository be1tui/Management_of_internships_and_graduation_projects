# Phase 2 — Parser PDF/DOCX và vị trí văn bản

**25/11/2026 · PASS cho các kiểm tra parser trên fixture QA.** Nhánh `feat/ai-plagiarism-detection`, base `879d242901059aea85f5e813dee447548833204b`. Chỉ dùng tài liệu tự tạo. Flag parser mặc định OFF và AI trên dữ liệu thật tiếp tục OFF.

## 1. Phạm vi triển khai

- `backend/app/modules/ai/document.py` và `interfaces.py` định nghĩa contract parser và các thành phần pipeline sau này. `extraction.py` trích PDF bằng pypdf 7.1.0, DOCX bằng python-docx 1.2.0 và lxml 6.0.2. Ghi thứ tự block, trang PDF, trạng thái và cảnh báo coverage. DOCX giữ đường dẫn paragraph/table/cell và dùng trạng thái cuối của tracked changes.
- `normalization.py` giữ chuỗi gốc và khoảng Unicode code point nửa mở, chuẩn hóa NFC/casefold, xử lý dấu tổ hợp, chữ đ, ký tự ẩn, cảnh báo trộn script và tạo kênh bỏ dấu trên cùng hệ token. Chunk tối đa 200 token, overlap 50, ưu tiên ngắt câu khi phù hợp. Khoảng đã loại và khoảng sang block khác có chunk riêng. Chính sách trích dẫn mặc định tắt.
- Chọn tokenizer từ chính tả Unicode với revision `unicode-orthographic-v1`. Dry-run underthesea 9.5.0 tìm được wheel trên Windows nhưng kéo thêm 15 gói, gồm client Hugging Face Hub và native core. Chọn tokenizer offline không thêm dependency để giữ offset xác định. Chất lượng từ ghép tiếng Việt cần đo ở Phase 4.
- `parser.py` kiểm flag, checksum fixture và hạn QA. Điểm vào cho file SV chỉ chấp nhận DB/bucket QA hiện có, kiểm scope/session/owner ở mỗi lần đọc và dùng `files.service.checked_content()` xác minh bytes từ MinIO. Kiểm lại sau đọc và trước trả kết quả.
- `parser_child.py` chạy dưới UID 10001, root filesystem chỉ đọc, mạng loopback, cgroup 512 MB, tối đa 2 CPU và 16 PID, tmpfs 128 MiB. Giới hạn 30 giây ở supervisor và tiến trình con, 30 MiB đầu vào, 300 trang, 25.000 block, 2 triệu ký tự, 250.000 token và 48 MiB đầu ra. Dùng Docker host QA làm supervisor, không cấp Docker socket cho API hoặc parser. Luồng nộp và xác minh hiện tại giữ theo contract cũ.

## 2. Bằng chứng thực thi

Windows PowerShell, Python 3.12.10, Docker Desktop, datn-qa PostgreSQL 17, MinIO và ClamAV 1.5.4/28193. Bản build cuối `datn-ai-parser:phase2` có manifest list `sha256:eea0a5ceced1bcb4ce68389b3752790561abd6b531f83b7d977f517d9b0cebfc`. Fixture PDF/DOCX được sinh trong test, không chứa nội dung của sinh viên thật.

| Phép kiểm | Exit | Kết quả |
|---|---:|---|
| `backend/.venv/Scripts/python.exe -m pip check` | 0 | Không có dependency lỗi. License metadata: python-docx MIT, lxml và pypdf BSD-3-Clause. |
| `docker build -t datn-ai-parser:phase2 backend` | 0 | Build cuối từ lockfile thành công. |
| `backend/.venv/Scripts/python.exe -X utf8 -m pytest -q backend/tests/test_ai_parser.py -p no:cacheprovider --tb=short` | 0 | 22 passed, 1 cảnh báo TestClient. |
| QA regression theo lệnh bên dưới | 0 | **56 passed**, 0 failed/skip, 1 cảnh báo TestClient, 22,01 giây. Gồm 22 unit parser, 2 test tích hợp parser và 32 test baseline. |
| `docker run --rm --network=none --user=10001:10001 datn-ai-parser:phase2 python -m app.modules.ai.parser_child .pdf keep` | 1 theo trình chạy lệnh | Thiếu RAM cap và filesystem chỉ đọc, tiến trình trả `ISOLATION_REQUIRED`. Lượt yêu cầu đối chiếu mã thoát gốc bị auto-review chặn do hết hạn mức. |
| `backend/.venv/Scripts/python.exe -m ruff check --no-cache backend/app backend/tests` | 0 | PASS. Ruff format --check trên 8 file Python Phase 2 đạt. |
| `npm.cmd run lint`, `npm.cmd run build`, `npm.cmd test` trong frontend | 0 từng lệnh | Typecheck/build đạt, 8 test đạt. Vite còn cảnh báo chunk lớn như baseline. |

Tái hiện trên project datn-qa đã được chuẩn bị theo Phase 0. Khởi động riêng db/minio/clamav/mailpit và kiểm VERSION của clamd trước khi chạy. Biến opt-in làm suite bật hai test tích hợp. Test tự cấp allowlist checksum cho fixture và tự hết hạn.

```powershell
docker build -t datn-ai-parser:phase2 backend
$env:DATN_AI_PARSER_QA='1'
backend/.venv/Scripts/python.exe -X utf8 scripts/run_qa_tests.py tests/test_ai_parser.py tests/test_ai_parser_qa.py tests/test_files.py tests/test_thesis_submissions_review.py tests/test_thesis_weekly.py tests/test_thesis_proposals.py tests/test_foundation.py --tb=line -p no:cacheprovider
```

Hai lượt phát triển trước đó đạt 51 và 55 test. Ruff từng phát hiện một biến thừa trong unit test, đã sửa và kiểm lại. Sau lượt cuối, `docker compose -p datn-qa --env-file tests/.runtime/qa.env -f compose.yaml -f compose.qa.yaml --profile dev stop db minio clamav mailpit` trả 0. Volume QA được giữ.

## 3. Nghiệm thu và giới hạn

| Tiêu chí | Kết quả |
|---|---|
| PDF Unicode/nhiều cột, PDF mixed/scan/trắng, PDF mã hóa và hỏng, DOCX có bảng lồng và tracked changes | PASS trên fixture. Trang ảnh và phần DOCX chưa hỗ trợ báo PARTIAL. |
| Offset Unicode, exclusion, chunk overlap và định danh vị trí qua các block | PASS trên fixture. |
| MIME/content, non-READY, chưa quét, thay bytes, ZIP ratio/path và quan hệ tài liệu ngoài | PASS trên suite. Test thay bytes dùng test double riêng, luồng upload → ClamAV → MinIO → parser dùng thành phần thật. |
| Cô lập và timeout | PASS trên Docker QA. Test dùng timeout ngắn để kích hoạt đường dọn toàn container và xác nhận slot QA đã trống. |
| Benchmark 100 trang, held-out lexical, OCR, full browser E2E và UAT | NOT RUN. |

P2. pypdf đọc text layer theo thứ tự trích xuất và ghi cảnh báo khi có dấu hiệu nhiều cột hoặc font legacy. Tọa độ đang lưu là gốc text, không phải bounding box từng ký tự. PDF có ảnh được đánh dấu thận trọng. Đầu/chân trang PDF chỉ mask khi cùng nội dung lặp ở biên ít nhất ba trang. Cover DOCX và bố cục phức tạp không được đoán từ tiêu đề. Hành vi này bảo toàn text đủ điều kiện và cần đánh giá sai lệch trên corpus QA ở Phase 4.

P2. Cô lập hiện dùng supervisor Docker trên host QA, cgroup v2 và một slot cho mỗi Docker daemon. Nếu supervisor chết trước khi container đã tạo được start thì slot có thể kẹt ở trạng thái Created. Kiểm trạng thái và dọn đúng container QA trước khi chạy lại. Tích hợp vòng đời worker và khôi phục sau crash thuộc Phase 5. Khi rollback vận hành, để flag OFF và dừng sử dụng supervisor QA.

## 4. Git và điểm dừng

Xem commit chứa Phase 2 bằng `git log -1 -- docs/ai/test-evidence/phase-02.md`. Giữ thay đổi .gitignore có sẵn của người dùng ngoài commit. Phase 3 dành cho migration schema ai, repository, corpus lifecycle, revision/snapshot và CLI dry-run sau xác nhận riêng.
