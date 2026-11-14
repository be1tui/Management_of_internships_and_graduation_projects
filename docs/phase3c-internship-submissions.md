# Phase 3C — bộ hồ sơ thực tập cuối kỳ theo phiên bản

Tiếp tục từ `6d7473b`, không chạy lại connector/patch cũ. Nối placement EXTERNAL đã duyệt tới báo cáo, minh chứng và phiếu đánh giá thật. Không có báo cáo tuần thực tập và chưa nghiệm thu toàn V1.

## Contract

| API /api/v1 | Hành vi |
|---|---|
| GET /internship-placements | scope=student/faculty, page/page_size/search literal; count/scope tại SQL. `enterprise` chưa mở, trả403 thay dữ liệu giả |
| GET /internship-placements/{id}/submissions | Lịch sử có phân trang/version DESC, owner hoặc FACULTY đúng khoa/offering |
| POST /internship-placements/{id}/final-submission | expected_revision, report_file_id, evaluation_file_id, evidences[{evidence_type,file_id hoặc url,description}], evaluation_score tự khai nullable |
| PATCH /internship-submissions/{id}/verify | FACULTY đúng scope, decision VERIFIED hoặc CHANGES_REQUESTED; reason và expected_revision bắt buộc |

GET placement JOIN student/class/offering/enterprise và vị trí từ nguồn external/partner thật; submission hiện tại là version lớn nhất. Không dùng bản đầu tùy ý làm hiện tại, không tạo hồ sơ/điểm mặc định để hết trạng thái rỗng. Mỗi page bị giới hạn tối đa100; FE page10 cho SV/page20 Khoa và search server; export toàn bộ scope vẫn thuộc Phase7, không xuất ngầm một trang rồi gọi là đầy đủ.

POST chỉ cho owner STUDENT, placement/enrollment ACTIVE và offering OPEN/ACTIVE, chưa qua internship_submission_deadline nếu đã cấu hình. Chỉ EXTERNAL trong lát cắt này; PARTNER cần quyền và phiếu qua đại diện DN, trả409/chưa mở trên form. Nộp lần đầu hoặc sau CHANGES_REQUESTED; SUBMITTED/VERIFIED không nộp đè. Bắt buộc báo cáo PDF/DOCX≤30MiB, phiếu PDF/DOCX/PNG/JPEG≤15MiB là hai file_id riêng, ≥1 và ≤30 minh chứng, mỗi minh chứng có đúng một file_id READY hoặc URL HTTP/HTTPS. Minh chứng file cho PDF/DOCX/PNG/JPEG/ZIP≤30MiB đã qua scanner; server không fetch URL. Tên/size/MIME lấy files, không nhận tên/size hay fallback ID do client bịa.

Khóa actor/session, enrollment/placement/offering, kiểm revision và lock file theo thứ tự ID ổn định. Tạo submission mới version+1 và evidences; không ghi đè file hoặc quyết định của version trước. `company_evaluations` tạo record mới PENDING, **score NULL**. Điểm tự khai (kể cả0) chỉ ở event COMPANY_FORM_UPLOADED, không gán thành điểm DN hay internship_grade/final_grade. Event INTERNSHIP_SUBMITTED gắn đúng evaluation_id và previous_submission_id để JOIN phiếu với từng phiên bản vì DA.sql không có FK submission→evaluation; không đoán phiếu mới nhất theo thời gian. Không thay DDL/trigger/FK.

PATCH chỉ quyết định version hiện tại SUBMITTED trong lượt học còn ACTIVE. CAS cũ409; lý do trắng422; file không còn READY409. VERIFIED kiểm đủ bộ và file chính chủ, ghi approval/audit/notification cùng transaction. VERIFIED của **hồ sơ** không tự đổi trạng thái PENDING/điểm của **phiếu DN**, không sinh điểm TT, không tự COMPLETED placement. Quy trình xác minh phiếu, chấm/phê duyệt điểm và correction cần triển khai riêng.

## File ACL và điểm công bố

FACULTY đúng khoa/offering chỉ được đọc report/evidence/signed evaluation gắn đúng submission và owner phải là student của enrollment. Cấp ticket/content đều kiểm lại role/scope; role hết hạn chặn ticket còn hạn. Không mở list mọi file của SV; ADMIN/TRAINING/ENTERPRISE/GVHD/hội đồng không bypass, scan vẫn chỉ owner. Giữ quyền đọc các phiên bản lịch sử trong scope.

DTO sinh viên không trả official company_evaluation.score. Điểm TT chỉ đọc từ **tt_score của final_grades is_current/PUBLISHED**; không lấy điểm internship_grades đã APPROVED trước công bố hay suy NULL thành0. DTO Khoa chỉ lấy internship_grade APPROVED thực, không tự tạo điểm khi chưa có. Điểm tự khai trả riêng có nhãn rõ. Fixture SQL kiểm official mark0/approved TT không lộ trước publish; không có ý nghĩa API chấm/công bố đã triển khai.

## Frontend, test và bàn giao

Giữ routes/layout/CSS/UI kit. Trang SV chọn đúng lượt học, form giữ revision khi bắt đầu upload, gửi file_id, bắt chọn loại từng minh chứng, không prefill link/demo/8.5/tên/size giả; error/loading/paging thật. Đổi lượt/page xóa draft file selection. Hiển thị report/phiếu/evidence qua FilePreview và lịch sử v1/v2 với lý do. Khoa list/paging/search thật, xem tài liệu đúng quyền, ApprovalModal reason cho cả xác minh và yêu cầu nộp lại. Không có toast “chốt điểm” từ xác minh hồ sơ; nút xác minh phiếu/chấm TT chưa mở, có giải thích cụ thể.

Test chính: backend/tests/test_internship_submissions.py; tests/e2e/internship-submission-smoke.mjs. MinIO/ClamAV thật, outer rollback và dọn exact keys, không seed runtime. Snapshot/patch phase3c cho nguồn gốc FE untracked; submission-types.ts mới tracked. Lock người dùng giữ nguyên, Linux web QA context theo G31. Kết quả chạy cụ thể ở test-results/progress.

Tiếp theo: xác minh phiếu DN và điểm TT theo reason/revision/nguồn hợp lệ, PARTNER/member/posting/apply/quota/transfer; file_id đề tài/tuần ĐATN/bài cuối kỳ/biên bản và ACL assignment; race độc lập submit/review, deadline biên/ngày nghỉ, grading-lock/correction, quota/retention/backup và công bố toàn hệ thống. Chưa nghiệm thu toàn Phase3/4 hoặc V1.
