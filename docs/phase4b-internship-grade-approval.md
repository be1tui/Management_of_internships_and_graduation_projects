# Phase 4B — phê duyệt điểm thực tập nội bộ từ nguồn đã xác minh

Tiếp tục từ `07dbdbf`. Phê duyệt điểm TT cho placement EXTERNAL sau khi hồ sơ và phiếu DN đã được xác minh; không có nghĩa công bố điểm tổng kết hoặc hoàn thành V1.

## API và nguồn điểm

| API /api/v1 | Contract |
|---|---|
| POST /internship-placements/{id}/grade | FACULTY đúng khoa/offering; score Decimal0..10 tối đa2số lẻ, reason≥10ký tự, expected_revision của placement và expected_policy_revision |
| POST /internship-placements/{id}/grade-corrections | FACULTY đúng scope; score/reason/expected_revision. Tạo bản APPROVED kế tiếp cho điểm TT trước khi final grade được tính |
| GET /internship-placements/{id}/grades | FACULTY đúng scope, page/page_size/count, lịch sử quyết định với source snapshot; SV/ADMIN/TRAINING/ENTERPRISE không bypass |

GET placement scope faculty bổ sung chính sách ACTIVE thực (id/version/effective_at/credits/weights/policy_json/revision); không giả policy mặc định nếu chưa cấu hình, không đưa policy vào DTO SV. CAS policy riêng phát hiện đổi policy trước phê duyệt; CAS placement gắn đúng latest submission/evaluation/revision. Khóa actor/session, recipient-user, enrollment/placement/offering, policy, source rows và files theo thứ tự ổn định. Policy phải ACTIVE và đã hiệu lực, không lấy DRAFT/FROZEN hoặc future-effective làm fallback.

Placement/enrollment ACTIVE và offering OPEN/ACTIVE, source EXTERNAL. Latest report VERIFIED, có minh chứng, exact company evaluation VERIFIED và score/verified_by/verified_at không NULL. Không lấy phiếu cũ hoặc tự khai làm nguồn. Tài liệu nguồn chính chủ/READY/scanned_at; đọc MinIO thật để kiểm size/SHA256 của report, phiếu và tệp minh chứng trước INSERT. Storage mất bytes/lỗi hash trả503 GRADE_FILE_UNAVAILABLE, không có grade/event thành công.

Điểm TT do Khoa thẩm định riêng trong0..10, có căn cứ trên báo cáo/minh chứng/phiếu; không tự coi bằng điểm DN hoặc tự áp công thức chưa có trong policy. API cho phép điểm0 và điểm không đạt, không ép NULL thành0 hay từ chối lưu điểm không đạt. Rubric conversion tự động chưa triển khai. Không cho tự phê duyệt điểm của chính mình khi tài khoản đồng thời có STUDENT/FACULTY; không dùng ADMIN bypass.

## Transaction, snapshot và lịch sử

INSERT internship_grades APPROVED gồm exact company_evaluation_id/score/approver_id/approved_at; giữ nguyên CHECK/unique/trg_internship_grade_source của DA.sql. Lưu report ID/version/revision, evaluation ID/revision/company_score, policy snapshot đầy đủ và revision, điểm TT/reason trong audit append-only INTERNSHIP_GRADE_APPROVED và approval_events cùng transaction. Bảng điểm không có cột policy_snapshot/version nên không tự thêm DDL; snapshot là event thật, không JOIN policy ACTIVE hiện tại rồi gán nhầm là căn cứ cũ. Thay policy sau này không thay snapshot đã duyệt.

Mỗi placement chỉ một APPROVED; request lặp trả409 GRADE_ALREADY_APPROVED. Correction chỉ nhận grade APPROVED còn snapshot gốc và nguồn phiếu VERIFIED; CAS placement, policy/source snapshot cũ được giữ nguyên. Transaction chuyển bản cũ sang SUPERSEDED nhưng không sửa score/source/approver, tạo bản APPROVED mới và append audit/approval events; notification chỉ chứa IDs/status. Score không đổi trả409, stale trả409. Nếu final grade đã CALCULATED/APPROVED/LOCKED/PUBLISHED, trả409 FINAL_GRADE_WORKFLOW_REQUIRED; không lách sang luồng này để sửa bảng điểm tổng kết. Lịch sử giữ các bản cũ/legacy, không bịa snapshot nếu legacy thiếu event. Người duyệt hiển thị từ JOIN staff.full_name hoặc username thật, không tên giả.

Không tự COMPLETED placement/enrollment, không tự tạo final_grades chưa đủ nguồn TT/GVHD/HĐ. Notification SV chỉ grade_id/placement_id/status, không score/reason/policy. DTO SV tiếp tục TTnull trước PUBLISHED và không có endpoint đọc lịch sử nội bộ; không lộ nguồn điểm qua GET grade history hoặc event notification.

## Frontend và kiểm thử

Giữ trang Khoa/drawer/ApprovalModal/UI kit/routes/CSS. Component InternshipGradeApproval hiển thị policy/source thực, ô TT trống, giữ snapshot khi mở modal, hiển thị điểm DN/TT/report version/policy version và yêu cầu căn cứ. Phê duyệt chỉ sau history load và nguồn đầy đủ; success là phê duyệt nội bộ, không toast công bố. Reload xem lịch sử/người duyệt/ngày/reason/snapshot; đã APPROVED không còn ô ghi đè. Có error/loading/paging thật; SV vẫn không thấy điểm chưa công bố.

API tests: test_internship_grade_approval.py; race: test_grade_approval_concurrency.py. Race dùng2session/connection thực và2actor Faculty trên datn_catalog_concurrency, dữ liệu xuất phát từ workflow API QA và MinIO thật; cùng snapshot chỉ1commit201/1duplicate409/1audit/1notification. Giữ append-only evidence, không DROP/TRUNCATE hoặc tắt trigger. Finally disable mọi actor copied/revoke sessions/remove grants, mark file metadata DELETED trong archive trước khi fixture nguồn xóa exact object keys; không gọi archive là DB rỗng. Eligibility fixture tạm để enrollment_id NULL rồi liên kết sau ACTIVE enrollment, đúng luồng import và FK gốc.

Edge internship-grade-approval-smoke.mjs nối sau13luồng trước: Khoa nhậpTT0/reason→APPROVED→duplicate409→reloadhistory; SV DTO TTnull/scoreDNnull và gradehistory403. Không giả API/storage. Patch/baseline phase4b cho FE gốc untracked; component/type mới tracked, lock người dùng giữ nguyên; kết quả cụ thể xem progress/test-results.

Correction điểm TT pre-final có test API/concurrency; chưa thay thế grade_appeals/grade_change_requests cho final grades. Tiếp theo: PARTNER/partnership/member/posting/quota/transfer và đánh giá DN qua đại diện; rubric và tổng hợp/duyệt/khóa/công bố sau đủ các nguồn; file_id/ACL ĐATN/biên bản, deadline toàn diện, retention/backup/restore. Chưa nghiệm thu Phase4/V1.
