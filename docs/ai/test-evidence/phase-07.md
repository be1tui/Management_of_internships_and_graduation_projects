# Phase 7 — Giao diện kiểm tra tương đồng

Ngày chạy theo múi giờ Việt Nam: 25/11/2026. Toàn bộ dữ liệu là fixture tự tạo. Phân hệ xử lý dữ liệu thật tiếp tục ở trạng thái OFF theo quyết định Phase 1.

## Luồng triển khai

| Vai trò | Màn hình và thao tác |
| --- | --- |
| Sinh viên | `/student/thesis` có tải PDF/DOCX nháp, quota, lịch sử nháp, báo cáo theo phiên bản nộp chính thức và giải trình. Hai luồng tải tệp dùng cùng dịch vụ file, mỗi luồng giữ tệp được chọn và kết quả riêng. |
| GVHD | `/advisor/students` mở báo cáo thuộc phân công, chọn phiên bản bài nộp và gửi nhận xét. |
| GVPB | `/reviewer/assignments` mở báo cáo của đúng `submission_version_id` trong phân công còn hiệu lực. Hiển thị đoạn khớp của bài nộp với nhãn nguồn ẩn danh. |
| Khoa | `/faculty/similarity` lọc đợt và trạng thái, xem phiên bản và lịch sử từng lần kiểm tra, ghi kết luận, xuất CSV/PDF, xác minh hoặc yêu cầu chỉnh sửa, kiểm lại tối đa 50 phiên bản, đối soát cuối đợt, nạp/thu hồi nguồn và xử lý tác vụ lỗi. Khoa có quyền theo phạm vi khoa được thao tác thêm kho lịch sử. `/faculty/defenses` gắn phiên bản cho lịch bảo vệ. |
| Hội đồng | `/council/schedules` xem tóm tắt phiên bản đã gắn, theo tình trạng phiên bảo vệ và tư cách thành viên. |
| Phòng Đào tạo | `/training/similarity` xem thống kê theo đợt và áp ngưỡng công bố nhóm từ API. |
| Quản trị | `/admin/similarity` xem số worker, hàng đợi và metadata tác vụ lỗi, thực hiện retry theo điều kiện backend. |
| Doanh nghiệp | Điều hướng theo vai trò hiện tại, không có mục kiểm tra tương đồng. API kiểm tra vai trò độc lập với giao diện. |

React Query tách theo định danh người dùng, phiên giao diện, vai trò và phiên bản quyền. Khi đổi vai trò, đăng nhập hoặc đăng xuất, dữ liệu tương đồng được dọn cùng truy vấn đang chạy. Request đọc truyền `AbortSignal`. Giao diện poll theo backoff khi còn tác vụ, tự dừng ở trạng thái cuối và tải lại lịch sử khi có kết quả. Báo cáo dựng highlight bằng JSX và offset code point, phân trang bằng chứng. Thống kê `null` được hiển thị là “Chưa tính được”. Chỉ đoạn của bài nộp và mã nguồn ẩn danh được hiển thị theo quyền QA đã duyệt. Dữ liệu nguồn nguyên văn chưa được cấp quyền xử lý cho giao diện này.

## Kiểm thử và tái hiện

Điều kiện chạy gồm PostgreSQL 17, MinIO, ClamAV, parser Docker `datn-ai-parser:phase2`, Vite và Microsoft Edge. Test browser mở Vite tại loopback cổng 3007 và Uvicorn cổng 8007. Request upload đi qua MinIO và ClamAV thật. Worker và parser xử lý tệp thật trong môi trường QA. Test dùng PostgreSQL qua transaction ngoài và rollback các bản ghi fixture. Fixture file service xóa đúng object của lượt chạy trong MinIO. Dữ liệu lâm thời của browser nằm trong thư mục pytest. Dùng phông DejaVu Sans có sẵn ở môi trường QA cho PDF tiếng Việt.

```powershell
$env:DATN_AI_BROWSER_QA='1'
$env:DATN_AI_PARSER_QA='1'
$env:AI_EXPORT_FONT_PATH=Join-Path $PWD 'tests/.runtime/phase6-DejaVuSans.ttf'
backend/.venv/Scripts/python.exe -X utf8 scripts/run_qa_tests.py tests/test_ai_ui.py tests/test_ai_api.py tests/test_ai_worker.py tests/test_ai_lexical.py tests/test_ai_corpus.py tests/test_ai_parser.py tests/test_ai_parser_qa.py tests/test_files.py tests/test_thesis_submissions_review.py tests/test_thesis_weekly.py tests/test_thesis_proposals.py tests/test_foundation.py --tb=short -p no:cacheprovider -s -x
```

Browser đi qua điều hướng và thao tác thực tế. Các bước chuẩn bị phân công phản biện, xác nhận đủ điều kiện và xếp lịch sử dụng API học vụ thật. Test xác nhận tệp tải xuống có chữ ký PDF hoặc BOM UTF-8, kiểm tra bảng ý kiến trong PostgreSQL sau khi hoàn thành, và kiểm tra drawer trên viewport 390 × 844 bằng thao tác Escape. Kiểm thử API bao phủ quyền truy cập, lọc trạng thái, dữ liệu phiên bản và tóm tắt đã gắn.

| Lệnh | Kết quả quan sát |
| --- | --- |
| Hồi quy QA với lệnh ở trên | Exit 0, 90 đạt trong 111,07 giây, gồm 1 kịch bản Edge trên stack thật. 0 lỗi, 0 bỏ qua, 1 cảnh báo TestClient. |
| `npm.cmd run lint` trong frontend | Exit 0. TypeScript `tsc --noEmit` đạt. |
| `npm.cmd run build` trong frontend | Exit 0. Vite 8.3.8 tạo bundle thành công, JS chính 1.427,81 kB trước gzip và 398,31 kB sau gzip. |
| `npm.cmd test` trong frontend | Exit 0. 8 đạt, 0 lỗi, 0 bỏ qua. |
| `python -m ruff check` đối với module AI và test API/browser | Exit 0. |
| `git diff --cached --check` | Exit 0. |

Kịch bản Edge đã đạt các luồng chính trên bản cuối: nộp nháp Word và hoàn lượt PDF trang trắng, nộp chính thức và giải trình, nhận xét GVHD/GVPB, Khoa kết luận và xác minh, tải CSV/PDF, gắn phiên bản Hội đồng, thống kê có ngưỡng công bố, xem vận hành, recheck, thu hồi nguồn, đổi vai trò và đăng xuất. Kiểm thử nghiệp vụ nạp nguồn, đối soát và retry nằm trong bộ API/worker. Trình duyệt kiểm tra các luồng đại diện bằng tài khoản fixture.

## Vấn đề phát hiện và xử lý

| Nguyên nhân | Tác động | Xử lý |
| --- | --- | --- |
| API danh sách đề xuất trả bản hiện hành, có thể thiếu trường `versions`. Trang sinh viên trước đó truy cập `.length` trực tiếp. | Trang đổ lỗi khi sinh viên có đề xuất thật trong fixture, chặn cả nộp báo cáo và xem kiểm tra tương đồng. | Đọc lịch sử có điều kiện khi response có trường. Lượt E2E kiểm chứng lại trên cùng dạng hồ sơ. |
| Trigger cơ sở dữ liệu yêu cầu đề tài đủ điều kiện trước khi xếp lịch và điều kiện học vụ yêu cầu hồ sơ đã xác minh. | Fixture xếp lịch quá sớm làm hỏng lượt browser khi đang chuẩn bị dữ liệu. | Xác minh bằng giao diện Khoa, cập nhật điều kiện qua API GVHD và xếp lịch qua API Khoa. |
| Windows cần biến môi trường Program Files để Playwright nhận Edge cài cho máy. Phiên đăng nhập cũ bị thay thế khi tải lại và xoay refresh cookie. | Hai lượt test dừng ở khâu tìm Edge và gọi API chuẩn bị phân công với access token cũ. | Truyền biến môi trường tìm Edge, đọc token mới từ phản hồi refresh trong harness. |
| Hai lần kiểm tra nháp trong cùng transaction ngoài của fixture có thể trùng mốc tạo. | Lượt hồi quy đầu có 89 test đạt và một lỗi browser do locator chọn nhầm kết quả Word khi kiểm tra PDF. | Chọn dòng theo trạng thái một phần và kiểm tra chính giá trị hiển thị của PDF. |
| Tham số lọc phạm vi nguồn là text, trong khi PostgreSQL dùng enum `ai.scope`. | Màn hình kho trả lỗi khi lọc theo phạm vi. | Ép kiểu tham số theo schema thực tế và thêm test API cho kho của đợt và kho lịch sử. |
| Vite phát cảnh báo chunk lớn hơn 500 kB, đã có từ baseline. Starlette phát cảnh báo deprecation của TestClient. | Build và test vẫn chạy, kết quả đo đóng gói chưa tương đương đánh giá tải trang. | Ghi nhận để so sánh baseline. |

## Phạm vi nghiệm thu

**PASS gate Phase 7.** Typecheck, build, unit frontend và hồi quy QA có E2E qua API, worker thật đều đạt với tài liệu tổng hợp. Nghiệm thu triển khai cho dữ liệu thật, UAT, benchmark toàn tuyến và khôi phục thuộc Phase 8.
