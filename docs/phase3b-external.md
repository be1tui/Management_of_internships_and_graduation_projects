# Phase 3B — giấy tiếp nhận thật và hồ sơ doanh nghiệp tự tìm

Tiếp tục từ Phase3A `b8c21fa`. Lát cắt này nối giấy tiếp nhận `file_id` với nghiệp vụ đầu tiên của Phase4; không có ý nghĩa toàn Phase3/4 hoặc V1 đã hoàn thành.

## API và nghiệp vụ

| Method/path /api/v1 | Hành vi |
|---|---|
| GET /external-company-requests/enrollments | STUDENT, chỉ lượt học ACTIVE của chính mình, offering OPEN/ACTIVE; không giả định enrollment đầu tiên |
| GET /external-company-requests | scope=student/faculty, scope là lựa chọn chế độ chứ không cấp quyền; phân trang/count/search literal server |
| POST /external-company-requests | enrollment_id, evidence_file_id và thông tin thực; student_id lấy phiên; không nhận evidence_file_name làm chứng cứ |
| PATCH /external-company-requests/{id}/review | FACULTY đúng khoa/offering, reason và expected_revision bắt buộc; START_VERIFYING trước APPROVE/CHANGES_REQUESTED/REJECT |

Sinh viên phải có enrollment ACTIVE và eligibility APPROVED/OVERRIDDEN; offering đang nhận hồ sơ; ngày bắt đầu/kết thúc nằm trong đợt và không đảo thứ tự. Giấy tiếp nhận phải chính chủ, READY có scanned_at, PDF/DOCX/PNG/JPEG≤15MiB. Kiểm file, consent strict boolean true, phiên bản thông báo `external-placement-v1` ở server; tên/size/MIME lấy từ files.

So sánh DATE của thời gian thực tập với ngày offering theo `Asia/Ho_Chi_Minh`, không cắt ngày UTC từ TIMESTAMPTZ vì có thể cho nhận ngày sớm hơn khi đợt mở lúc nửa đêm Việt Nam. Test kiểm ngày trước ranh giới bị422, đúng ngày đầu/cuối được nhận.

Khóa actor/session, enrollment/offering để serialize tạo hồ sơ/placement; không nhận hồ sơ khác khi còn hồ sơ mở hoặc placement ACTIVE/PENDING. Tax code normalize uppercase và advisory lock chống tạo trùng; chỉ reuse doanh nghiệp khi tên pháp lý/địa chỉ khớp và ACTIVE, không ghi đè danh tính/liên hệ bản ghi đã tồn tại. Sai khác trả409 cho Khoa đối chiếu. MST rỗng không tự suy đoán doanh nghiệp nào là trùng.

Luồng SUBMITTED→VERIFYING→APPROVED/CHANGES_REQUESTED/REJECTED. APPROVE chỉ khi minh chứng và consent vẫn đạt, enrollment/eligibility/enterprise còn hợp lệ; ghi trạng thái APPROVED rồi INSERT placement source=EXTERNAL/status=ACTIVE, faculty approval cùng transaction. Unique index và trigger SQL gốc giữ nguyên. Không tạo member, partnership, tài khoản DN hay quyền tuyển/CV. Approval/audit/notification lưu cùng transaction, không ghi đè quyết định đã kết luận; revision cũ409, scope ngoài404/role sai403.

CHANGES_REQUESTED được bổ sung bằng POST hồ sơ mới có replaces_request_id. Khóa và kiểm đúng owner/enrollment/trạng thái, chuyển hồ sơ cũ WITHDRAWN rồi tạo mới atomically; giữ nguyên file, người duyệt, reason và audit/consent cũ. REJECTED có thể gửi đề nghị mới; không xóa lịch sử. Thay đổi doanh nghiệp khi đã có placement phải qua quy trình chuyển nơi chưa triển khai.

## Mapping SQL và quyền file

Không thêm cột hoặc sửa DA.sql. `work_mode`, `contact_position`, phiên bản thông báo/consent và request thay thế được lưu trong audit append-only `EXTERNAL_SUBMITTED`, đọc JOIN theo đúng request; thời điểm consent là thời điểm event do DB tạo. Không bịa timestamp/thuộc tính nếu hồ sơ legacy không có event; hồ sơ thiếu consent hiện hành không được approve. Các trường nghiệp vụ có cột dùng external_company_requests/enterprises gốc.

File metadata/download/content nay cho phép thêm FACULTY có role còn hiệu lực đúng khoa/offering của external request trỏ **đúng file evidence** và owner phải là student của enrollment. Kiểm lại scope ở cả lúc cấp ticket và khi đọc content; role hết hạn/mất scope làm ticket đang còn hạn bị chặn. Không cho Khoa scan lại file người khác, list files vẫn chỉ own. ADMIN/TRAINING/DN/GVHD/hội đồng không có bypass; CV chưa được mở cho DN. Không mở quyền đọc mọi file của SV chỉ vì cùng khoa.

## Frontend và bàn giao

Giữ routes/layout/CSS/UI kit. Form sinh viên chọn lượt học thực từ DB, không ngày mặc định cố định, không tên file fallback; privacy notice thể hiện đúng mục đích và version. Có loading/error/empty/pagination và hồ sơ bổ sung mới giữ lịch sử. FilePreview nhận file_id thật. Khoa dùng server paging/search, drawer xem giấy tiếp nhận đúng bytes và ApprovalModal reason cho mọi bước; revision chụp từ hồ sơ đang quyết định, refetch không tự nâng snapshot. Phải bắt đầu xác minh trước khi có nút kết luận.

Nguồn frontend gốc untracked được lưu patch/baseline `phase3b`; file external-types.ts mới track trực tiếp. Không apply patch lặp hoặc chạy script connect cũ lên source đã sửa. Lock người dùng vẫn giữ nguyên, build QA context theo G31. Kết quả test cụ thể nằm ở docs/testing/test-results.md và docs/progress.md.

Phần còn lại: concurrency độc lập cho submit/review/replacement, quyết định sát ngày hết đợt/role expiration trong transaction, chuẩn hóa reuse identity đa biến thể, workflow chuyển nơi và UI placements, partnership/member/posting/apply/quota, hồ sơ cuối kỳ/điểm TT; các form đề tài/báo cáo/biên bản còn phải nối file_id. Chưa nghiệm thu toàn V1.
