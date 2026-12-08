# Phase 8 — Nghiệm thu MVP

**Trạng thái PARTIAL.** Base `c14edb4294abaf24c245637f5f186972f0bd767c`, nhánh `feat/ai-plagiarism-detection`. Ngày chạy 25/11/2026, giờ Việt Nam. Dữ liệu QA là tài liệu tự tạo và người dùng fixture. Xử lý dữ liệu thật vẫn OFF.

## Môi trường và phạm vi

Windows 11 Pro 10.0.26300 trên Intel Core i7-1260P. Docker Desktop engine Linux x86-64 29.9.3, kernel WSL2 6.18.58.1, 16 CPU, 8.164.081.664 byte RAM. PostgreSQL 17, MinIO, ClamAV và Mailpit trên project `datn-qa`. Browser Edge và API Vite/Uvicorn chạy cục bộ. Parser đo qua Docker, dùng cấu hình cô lập, không mạng. Cấu hình máy và phân bổ tài nguyên của phép đo thăm dò được ghi riêng với gate tham chiếu trong Phase 1.

Python 3.12.10, Node 24.22.1, Edge 158.0.4370.33, PostgreSQL 17.12, `shared_buffers=128MB`, `work_mem=4MB`. Container PostgreSQL QA chưa được giới hạn 2 vCPU như cấu hình tham chiếu. Worker đo trên host, tiến trình parser chạy trong Docker với 2 CPU và giới hạn 512.000.000 byte. Image parser cục bộ có ID `sha256:eea0a5ceced1bcb4ce68389b3752790561abd6b531f83b7d977f517d9b0cebfc`.

## Kiểm thử thực hiện

Các lệnh chạy từ repository DATN, trừ lệnh npm chạy trong `frontend`.

| Kiểm thử | Lệnh hoặc bằng chứng | Kết quả |
| --- | --- | --- |
| Hồi quy toàn bộ backend và E2E AI, lượt đầu từ base Phase 7 | Đặt `DATN_AI_BROWSER_QA=1`, `DATN_AI_PARSER_QA=1` và `AI_EXPORT_FONT_PATH` trỏ font QA. Chạy `backend/.venv/Scripts/python.exe -X utf8 scripts/run_qa_tests.py --tb=short -p no:cacheprovider -ra --durations=8`. | Exit 0. 271 đạt, 0 lỗi, 0 bỏ qua trong 358,47 giây. Edge AI 40,45 giây. Cảnh báo TestClient đã có từ trước. |
| Hồi quy toàn bộ trên bản cuối | Cùng lệnh, chạy sau sửa truy xuất PostgreSQL theo lô và thêm test allowlist file. | Exit 0. 272 đạt, 0 lỗi, 0 bỏ qua trong 343,60 giây. Edge AI 44,60 giây. |
| Frontend | `npm.cmd run lint`, `npm.cmd run build`, `npm.cmd test` | Tất cả exit 0. 8 test đạt. Vite vẫn báo bundle trên 500 kB. |
| Edge hồi quy DATN | `backend/.venv/Scripts/python.exe -X utf8 scripts/run_qa_tests.py --browser` | Exit 0 sau khi cập nhật locator học vụ. Cả 14 script trong runner đã chạy. User, phiên đăng nhập và audit fixture được rollback. |
| Chất lượng lexical held-out | Đặt `PYTHONPATH=backend`, chạy `backend/.venv/Scripts/python.exe -X utf8 backend/scripts/evaluate_plagiarism.py --split held-out`. | Exit 0. Revision `lexical-v1`, corpus `vi-synthetic-groups-v1`, SHA-256 manifest `cf71ace8896d30d13c1d6cb2ee88bb404a422d9ba14ecd04309ec48b70277a45`. |
| Backup/restore trên fixture cả DB và object | Đặt `PYTHONPATH=backend`, chạy `backend/.venv/Scripts/python.exe -X utf8 -m scripts.verify_ai_restore`. | Exit 0. Alembic head `0004_ai_api`, 57 bảng public qua xác minh catalog, phục hồi object MinIO khớp SHA-256, áp lại revoke hai lần chỉ tạo một audit và file học vụ vẫn READY. |

### Chất lượng held-out

Mỗi nhóm có 100 tài liệu và 100 nhóm nguồn độc lập. Tập và cấu hình giữ nguyên theo Phase 4. [Kết quả có mẫu số và khoảng tin cậy](phase-04-held-out.json).

| Gate | Kết quả QA tổng hợp | Trạng thái |
| --- | --- | --- |
| Exact token recall ≥ 95% | 3.153 / 3.153, 100% | PASS |
| Near-exact token F1 ≥ 85% | TP 4.340, FP 9, FN 0; F1 99,896% | PASS |
| Same-topic lexical pair FPR ≤ 5% | 0 / 100, 0% | PASS |
| Unrelated | 0 / 100 cặp báo trùng | PASS |
| Retrieval và attribution | Recall@1/5/20 đều 200 / 200. Gán nguồn 200 / 200 đoạn ghép. Segment TP 200, FP 101, FN 0. | Đã đo |

Số đo này dùng nguồn tổng hợp theo protocol. Giá trị thực tế trên tập đại diện của trường còn cần đánh giá sau khi chính sách cho phép.

### Pipeline PostgreSQL và PDF 100 trang

Từ root trên PowerShell, sau khi các dịch vụ QA và image parser sẵn sàng.

```powershell
$env:DATN_AI_BENCHMARK_QA='1'
$env:AI_EXPORT_FONT_PATH=Join-Path $PWD 'tests/.runtime/phase6-DejaVuSans.ttf'
backend/.venv/Scripts/python.exe -X utf8 scripts/run_qa_tests.py tests/bench_ai_pipeline.py -s --tb=short -p no:cacheprovider
```

Fixture dùng PDF có 100 trang và khoảng 50.000 từ trước loại trừ, cùng 1.000 tệp DOCX ngắn tự tạo qua 4 nhóm từ vựng. Nguồn được tải, quét, parse và lập chỉ mục trước. Đo khi nộp phiên bản mới qua API và lấy kết quả từ transaction đã commit trong PostgreSQL scratch. Mỗi lần worker đọc MinIO, quét ClamAV, gọi parser Docker và đối chiếu trên cùng revision kho. Lượt đầu được tách riêng, tiếp theo là 20 lượt liên tiếp với concurrency 1. Parser chạy trong container mới ở mỗi lượt. Kiểm tra chính của mô hình tham chiếu vẫn dùng cấu hình tài nguyên và phương thức đo RAM đã chốt ở Phase 1.

Ở lượt smoke 100 nguồn trên cùng checksum PDF, truy xuất từng đoạn chạm ngân sách 5 giây. Lượt warm mất 8,3267 giây và trả PARTIAL với 1.300 token khớp. Sau khi chuyển sang truy xuất theo lô 64 đoạn, lượt warm mất 3,9789 giây, riêng truy xuất mất 0,547 giây, đủ 5.000 token khớp và không có cảnh báo. Mỗi lượt smoke có 1 cold và 1 warm, dùng để xác nhận hành vi. SQL theo lô vẫn lọc membership snapshot, giữ thứ tự xếp hạng và giữ các giới hạn thời gian, chunk, nguồn và cặp ứng viên.

Lượt 1.000 nguồn trên mã cuối exit 0, 1 test đạt trong 266,59 giây. Cold mất 6,1945 giây. Cả 20 lượt warm có báo cáo `SUCCEEDED` và không có lỗi, timeout hay cảnh báo. Kết quả cuối đọc 100/100 trang, 50.000 token, 5.000 đoạn đích và khớp đúng 5.000 token dự kiến. Chuẩn bị kho mất 93,494 giây, có 1.000 chunk nguồn, 4.595.712 byte gồm bảng và index, riêng index 2.031.616 byte. Một truy vấn 64 đoạn được lưu kế hoạch thực thi. Mẫu xuất PDF lớn trả 409 theo giới hạn 100 đoạn của export đồng bộ. Các bản xuất hợp lệ được kiểm tra qua API và Edge. [JSON của benchmark](phase-08-pipeline-1000.json).

| Công đoạn warm | p50 (giây) | p95 (giây) | max (giây) |
| --- | ---: | ---: | ---: |
| Từ nộp đến report commit | 6,8844 | 7,8765 | 8,0209 |
| API tạo phiên bản và enqueue | 0,1006 | 0,1190 | 0,1435 |
| Sau enqueue đến claim bằng worker chạy từng lượt | 0,0147 | 0,0195 | 0,0211 |
| Đọc từ MinIO | 0,0310 | 0,0320 | 0,0460 |
| Quét lại và parse | 2,8355 | 3,1560 | 3,4530 |
| Fingerprint đích | 0,4455 | 0,4850 | 0,5160 |
| Truy xuất PostgreSQL | 2,6570 | 2,9690 | 3,3120 |
| Căn chỉnh | 0,6100 | 0,6250 | 0,6720 |
| Ghi và commit | 0,1560 | 0,1880 | 0,2180 |

Peak working set của tiến trình host gồm harness, chuẩn bị fixture và worker là 358.555.648 byte. Số này đo riêng tiến trình host, còn parser là tiến trình ở container khác. Cgroup PostgreSQL báo đỉnh tích lũy 487.796.736 byte sau benchmark, trong phiên QA có cả hồi quy. Gate hiệu năng tham chiếu **NOT RUN** vì chưa chạy trên cấu hình tài nguyên đã chốt và chưa đo peak RAM đúng biên worker/parser. Các lượt mở rộng 10.000 nguồn và concurrency 2/4 cũng **NOT RUN**. Kết quả thăm dò 7,8765 giây thấp hơn mục tiêu 15 giây trong cấu hình đã đo, chưa dùng để chốt gate tham chiếu.

## Sự cố kiểm thử và sửa

| Nguyên nhân | Tác động | Xử lý |
| --- | --- | --- |
| Giới hạn 32.767 ký tự mỗi biến môi trường của Python trên Windows | Không thể nạp 1.000 SHA-256 từ biến JSON. | Hỗ trợ tệp allowlist QA giới hạn kích thước và bắt buộc một nguồn cấu hình. Test xác minh xóa checksum có hiệu lực ở lần đọc mới, sai định dạng, hết hạn và flag OFF. |
| Harness benchmark dùng capture logger thay vì nhận sự kiện worker trực tiếp | Lượt đầu đã chuẩn bị 1.000 nguồn nhưng dừng do thiếu timestamp claim, nên exit 1 và không có thống kê đại diện. | Observer chỉ ghi thời gian và sự kiện phát ra từ luồng worker thật. Smoke xác nhận có số đo các tầng. |
| Selector kịch bản học vụ E2E chờ nhãn cũ `Chuyển sang OPEN` | Runner toàn hệ thống dừng ở bước mở đợt sau khi tạo thành công. Lỗi nhãn có trong source base Phase 7. | Dùng nhãn hiện tại của hai thao tác và xác minh trạng thái mới từ response API. |

Ruff toàn bộ backend và script restore đạt. Chạy unit parser trên sandbox gặp quyền truy cập thư mục temp Pytest của Windows. Chạy lại với thư mục temp trong workspace đạt 23/23, gồm kiểm tra allowlist file. Không cần chỉnh quyền thư mục của người dùng.

Sau hồi quy cuối, database `datn_tests` còn 0 job, 0 report, 0 review và 0 binding. Đã dừng PostgreSQL, MinIO, ClamAV và Mailpit được khởi động cho Phase 8.

## Ma trận nghiệm thu

| Điều kiện | Bằng chứng hoặc phụ thuộc |
| --- | --- |
| An toàn, quyền và tương thích hồ sơ | PASS trong phạm vi hồi quy QA. Hồi quy API, parser, worker, storage, quota và ACL bao gồm file không READY, checksum, quyền khác phiên bản/Khoa, revoke và bản xuất CSV/PDF. |
| Backup/restore | Đạt diễn tập QA. PostgreSQL phục hồi vào DB tạo mới. Object phục hồi vào bucket riêng. Revoke được áp trước khi kiểm tra cơ sở dữ liệu đã phục hồi. [Quy trình vận hành](../runbook.md). |
| Performance gate 15 giây / 512 MB | P1, NOT RUN trên đúng cấu hình tham chiếu. Có kết quả thăm dò thật cho 1.000 nguồn, 100 trang và 20 lượt warm. |
| Chính sách trường | P1, BLOCKED. Phê duyệt trước đó giới hạn ở fixture QA. Điều kiện sử dụng, lưu giữ, xử lý yêu cầu thu hồi và căn cứ triển khai với dữ liệu thật cần xác nhận chính thức. |
| UAT | P1, NOT RUN. Test tự động dùng vai trò fixture. Xác nhận UAT cần người có quyền đại diện cho nghiệp vụ học vụ theo đặc tả. |

### Kịch bản UAT để ghi nhận xác nhận

- Sinh viên kiểm tra một Word và một PDF, đối chiếu quota với trạng thái tác vụ, nộp phiên bản chính thức và gửi giải trình.
- GVHD và GVPB kiểm tra phiên bản trước/sau thay đổi phân công, ghi nhận xét và xác minh quyền hiển thị bằng chứng.
- Khoa kiểm tra đối soát, xác minh, xuất dữ liệu và so sánh báo cáo trước/sau thu hồi. Hội đồng xem bản đã gắn. Phòng Đào tạo xác nhận ngưỡng tổng hợp và Quản trị đối chiếu dữ liệu vận hành.
- Ghi người có quyền xác nhận, vai trò, ngày, tập fixture, mã test, kết quả, phát hiện và quyết định chấp nhận. Các trường xác nhận đang để mở.

Gate tổng thể chỉ PASS khi các phép đo tham chiếu, chính sách trường và UAT đều có bằng chứng đạt.
