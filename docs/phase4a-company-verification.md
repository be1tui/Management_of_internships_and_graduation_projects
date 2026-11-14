# Phase 4A — Khoa đối chiếu phiếu đánh giá DN tự tìm

Tiếp tục sau `bf56f3c` (hồ sơ cuối kỳ3C), không làm lại upload/submission. Đây là bước xác minh nguồn phiếu; phê duyệt điểm Thực tập và công bố điểm là các workflow riêng chưa hoàn thành.

## API và điều kiện

`PATCH /api/v1/company-evaluations/{evaluation_id}/verify`, FACULTY còn quyền đúng khoa/offering của placement EXTERNAL. JSON bắt buộc decision, reason, expected_revision của phiếu và expected_submission_revision của bộ hồ sơ. VERIFIED cần thêm score Decimal0..10 tối đa2số lẻ và evaluator_name đã đối chiếu; CHANGES_REQUESTED không nhận score/evaluator_name xác minh.

Khóa actor/session, student recipient theo thứ tự trước enrollment/placement/offering rồi phiếu/file. Kiểm lại role/scope dưới khóa, latest submission gắn đúng evaluation_id qua event3C, report VERIFIED, evaluation PENDING, placement/enrollment ACTIVE và offering OPEN/ACTIVE. Không lấy phiên bản cũ, không ghi đè phiếu đã kết luận. Scope ngoài404/role sai403, stale phiếu hoặc report409, thiếu reason/score/signer422. PARTNER và quyền đại diện DN còn cần workflow liên kết; không mở bằng role query.

VERIFIED kiểm signed_file chính chủ, READY/scanned_at, PDF/DOCX/PNG/JPEG≤15MiB; ghi score/evaluator_name/verified_by/verified_at thực cùng approval_event gắn submission_id, audit before-status/after/reason và notification. Không sao chép điểm tự khai, không tự tạo internship_grade/final_grade, không tự COMPLETED placement. Điểm0 được giữ, không coi là thiếu.

CHANGES_REQUESTED để score/verified_by/verified_at NULL, reviewer và căn cứ nằm trong approval/audit. Cùng transaction chuyển report VERIFIED→CHANGES_REQUESTED để SV nộp phiên bản bổ sung mới theo3C, giữ phiếu/file/decision cũ; không sửa bytes/version trước. Update timestamp dùng bind datetime có kiểu rõ ràng, tránh PostgreSQL suy kiểu khác nhau khi dùng chung status trong UPDATE và CASE.

## Bảo vệ nguồn và DTO

Chặn thay đổi report/submission/phiếu khi có internship_grade APPROVED hoặc final_grade CALCULATED/APPROVED/LOCKED/PUBLISHED của enrollment. Trả409 GRADING_PROTECTED để yêu cầu workflow đính chính riêng, không âm thầm đổi nguồn đang dùng. Guard này không triển khai thay quy trình correction, không cho xóa trạng thái/audit để sửa lén.

Revision phiếu được tạo theo DTO từng scope **sau** khi che official score của SV; không cung cấp fingerprint tính trực tiếp từ điểm bí mật rồi cho dò ngược. SV vẫn thấy self_declared_score riêng/status/phiếu của mình, score official NULL; TT chỉ đọc snapshot PUBLISHED như3C. Khoa có điểm trên phiếu sau khi xác minh, chưa có điểm TT đã phê duyệt. Không thay DA.sql/FK/trigger/DDL.

## Frontend và kiểm thử

Giữ trang Khoa/drawer/ApprovalModal/UI kit/CSS/routes. Chỉ khi report VERIFIED/evaluation PENDING mới mở ô điểm và signer **trống**, không prefill8.5 hay tự khai. Modal giữ snapshot cả report/phiếu/điểm/signer với căn cứ bắt buộc; refetch không nâng revision đang xác nhận. Thành công thông báo ghi quyết định phiếu, không toast chốt TT. VERIFIED không còn nút ghi đè; Phê duyệt điểm TT vẫn disabled và giải thích. Yêu cầu bổ sung mở lại form SV bằng trạng thái thật.

API tests `test_company_verification.py`: score thật khác tự khai,0, invalid/nonfinite/precision/name/reason, scope/stale/file READY, reopen report/new version/phiếu cũ và guard nguồn điểm đã dùng. Edge `company-verification-smoke.mjs`: phiếu v2 từ3C → Khoa nhập0/signer/reason → VERIFIED → actual API replay old CAS409 → reload read-only → SV scoreNULL/TTnull. Fixture SQL calculated grade chỉ để kiểm protection, không coi API chấm/khóa đã có. Thông số test cụ thể ở progress/test-results.

FE gốc untracked được lưu patch/baseline phase4a, không commit nguyên nguồn người dùng hoặc lock. Còn phải làm: phê duyệt/chấm TT, grading policy/rubric/version/history/correction/lock/publication, partner flow/enterprise scope, concurrency độc lập và mọi form/ACL ĐATN. Chưa nghiệm thu V1.
