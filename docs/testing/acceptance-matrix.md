# Ma trận nghiệm thu V1.2

BACKEND_PASS chỉ có nghĩa testcase backend chỉ định đã chạy, chưa nghiệm thu trọn V1 hay browser đủ role. TODO vẫn bắt buộc triển khai. Mapping màn hình/action/API/SQL/role trong docs/architecture, test cụ thể ở backend/tests và tests/e2e.

| ID | Đặc tả từ tài liệu | Trạng thái | Bằng chứng |
|---|---|---|---|
| UC-37 | ## 2.5. Đăng nhập hệ thống (UC-37) | IN_PROGRESS | Còn thiếu testcase đầy đủ/E2E |
| UC-38 | ## 2.6. Hồ sơ cá nhân và cập nhật thông tin (UC-38) | IN_PROGRESS | Còn thiếu testcase đầy đủ/E2E |
| UC-39 | ## 2.7. Quên mật khẩu và đặt lại qua email (UC-39) | IN_PROGRESS | Còn thiếu testcase đầy đủ/E2E |
| UC-40 | ## 2.8. Đổi mật khẩu, đăng xuất và quản lý phiên (UC-40) | IN_PROGRESS | Còn thiếu testcase đầy đủ/E2E |
| UC-41 | Bổ sung use case: UC-37 Đăng nhập và xác thực đa vai trò; UC-38 Xem/cập nhật hồ sơ; UC-39 Quên/đặt lại mật khẩu; UC-40 Đổi mật khẩu, đăng xuất và quản lý phiên; UC-41 Kích hoạt qua lời mời. Các UC được hiện thực qua các API và bảng dữ liệu ở mục 10.8, 11.6, 12.5, 14.5, 16.3. | TODO | Chưa triển khai/kiểm thử backend |
| UC-01 | Quản trị Đăng nhập/đổi mật khẩu/khôi phục, RBAC, quản lý account. | IN_PROGRESS | test_role_management.py + admin-access/invited-login smoke: role/scope/time/invite/revoke-session/notification và CAS 2connection PASS; chưa mọi auth form/8role/multi-tab/rapid reload |
| UC-02 | Đào tạo Mở năm học, học kỳ, đợt, thời hạn, chính sách điểm. | IN_PROGRESS | test_academic.py + test_catalog_changes.py + academic/catalog smoke: CRUD danh mục có reason/scope/FK/revision và 2 connection PASS, offering/policy PASS; các luồng Phase2 khác còn thiếu |
| UC-03 | Đào tạo Nhập danh sách SV, lớp/ngành, đăng ký học phần Excel. | IN_PROGRESS | test_student_accounts/student_profiles/staff_profiles + bulk/student/staff smoke: SV và staff create/read/edit/validity/audit PASS; role management/chuyển lớp/khoa/bulk staff còn thiếu |
| UC-04 | Khoa Lập GVHD và chỉ tiêu; phân công từng sinh viên. | BACKEND_PASS | test_staff_profiles.py + test_thesis_proposals.py (capacity/assignment/faculty scope); chưa E2E browser riêng |
| UC-05 | Khoa Xác thực pháp nhân/hợp đồng liên kết doanh nghiệp. | BACKEND_PASS | test_partnerships.py (approve/reject/suspend/expire/audit); chưa E2E browser riêng |
| UC-06 | Doanh nghiệp Nhận thư mời tài khoản và quản lý người tuyển dụng. | BACKEND_PASS | test_partnerships.py + test_role_management.py (enterprise invite-member/accept/scope); chưa E2E browser riêng |
| UC-07 | Doanh nghiệp Đăng/sửa/đóng tin tuyển thực tập. | BACKEND_PASS | test_postings.py (ACTIVE partnership/quota/close/scope); chưa E2E browser riêng |
| UC-08 | Sinh viên Nộp CV vào tin phù hợp. | BACKEND_PASS | test_applications.py + test_student_cvs.py (eligibility/READY CV/apply/duplicate); chưa E2E browser riêng |
| UC-09 | Doanh nghiệp Lọc CV ứng viên và chọn đạt/từ chối. | BACKEND_PASS | test_applications.py + test_application_flow.py (filter/offer RESERVED/reject/scope); chưa E2E browser riêng |
| UC-10 | Sinh viên Xác nhận trúng tuyển từ đối tác. | BACKEND_PASS | test_application_flow.py (student accept/decline/placement PARTNER); chưa E2E browser riêng |
| UC-11 | Sinh viên Đăng ký DN tự tìm kèm giấy tiếp nhận. | BACKEND_PASS | test_external_requests.py + external-company-smoke.mjs: enrollment/READY file_id/consent-version/submit/list/replacement-history |
| UC-12 | Khoa Duyệt/từ chối/yêu cầu bổ sung DN tự tìm. | BACKEND_PASS | test_external_requests.py + external-company-smoke.mjs: FACULTY scope, VERIFYING/reason/revision, APPROVED tạo EXTERNAL placement, notifications |
| UC-13 | Khoa Chốt nơi thực tập và xử lý chuyển nơi. | BACKEND_PASS | test_placement_transfer.py (transfer từ APPROVED/CONFIRMED_BY_FACULTY, TRANSFERRED→ACTIVE, trigger source check, audit) |
| UC-14 | Sinh viên Nộp bộ hồ sơ TT cuối kỳ. | BACKEND_PASS | test_internship_submissions.py + internship-submission-smoke.mjs (3 loại tài liệu/file_id/versioning/deadline) |
| UC-15 | Doanh nghiệp Gửi phiếu chấm TT (DN có tài khoản). | BACKEND_PASS | test_company_evaluation_submit.py (partner submit evaluation/scope/audit); chưa E2E browser riêng |
| UC-16 | Khoa Kiểm chứng phiếu, duyệt điểm TT. | BACKEND_PASS | test_company_verification.py + test_internship_grade_approval.py + test_grade_approval_concurrency.py + smoke: verified sources/policy CAS/manual TT/correction/hidden SV PASS |
| UC-17 | Sinh viên Nộp đề xuất đề tài cùng DOCX đặc tả. | BACKEND_PASS | test_thesis_proposals.py (student submit DOCX file_id/revision/scope); chưa E2E browser riêng |
| UC-18 | GVHD Gợi ý/giao đề tài cho SV. | BACKEND_PASS | test_thesis_proposals.py (advisor topic pool/assign/quota); chưa E2E browser riêng |
| UC-19 | GVHD Thẩm định đề xuất, trả nhận xét. | BACKEND_PASS | test_thesis_proposals.py (advisor review/request-changes/approve); chưa E2E browser riêng |
| UC-20 | Khoa Duyệt chính thức / chặn trùng đề tài. | BACKEND_PASS | test_thesis_proposals.py (faculty approve/unique assignment/audit); chưa E2E browser riêng |
| UC-21 | GVHD Thiết lập mốc và tuần báo cáo. | BACKEND_PASS | test_thesis_weekly.py (milestone/weekly schedule/scope); chưa E2E browser riêng |
| UC-22 | Sinh viên Nộp, sửa báo cáo tuần kèm file excel/GitHub. | BACKEND_PASS | test_thesis_weekly.py (weekly report file_id/GitHub/revision/late flag); chưa E2E browser riêng |
| UC-23 | GVHD Xem minh chứng, nhận xét, yêu cầu sửa. | BACKEND_PASS | test_thesis_weekly.py (advisor review/revision_requests/audit); chưa E2E browser riêng |
| UC-24 | Hệ thống Nhắc tuần chậm/nộp sắp đến hạn. | BACKEND_PASS | test_scheduler_and_reports.py (scheduler expiry 72h & weekly due/overdue reminder không trùng 24h) |
| UC-25 | Sinh viên Nộp báo cáo, mã nguồn, slide cuối kỳ. | BACKEND_PASS | test_thesis_submissions_review.py (final submission report/source/slide file_id); chưa E2E browser riêng |
| UC-26 | GVHD Chấm rubric và xét điều kiện bảo vệ. | BACKEND_PASS | test_thesis_submissions_review.py (advisor/reviewer rubric score & defense eligibility); chưa E2E browser riêng |
| UC-27 | Khoa Thành lập HĐ, xếp lịch/địa điểm. | BACKEND_PASS | test_defenses.py (panel/room/GiST overlap exclusion/schedule); chưa E2E browser riêng |
| UC-28 | Hội đồng Nhập điểm từng thành viên/tiêu chí. | BACKEND_PASS | test_defenses.py (member scoring/rubric/required check); chưa E2E browser riêng |
| UC-29 | Thư ký Chốt biên bản và điểm HĐ. | BACKEND_PASS | test_defenses.py (secretary minutes/finalize/absent excused); chưa E2E browser riêng |
| UC-30 | Đào tạo Tính điểm, khóa/công bố bảng điểm. | BACKEND_PASS | test_final_grades.py (calculate HALF_UP/lock/publish/policy_snapshot); chưa E2E browser riêng |
| UC-31 | Sinh viên Xem điểm và yêu cầu phúc khảo. | BACKEND_PASS | test_grade_appeals.py (GET PUBLISHED/rounded score/POST appeal); chưa E2E browser riêng |
| UC-32 | Đào tạo Xử lý phúc khảo, điều chỉnh hợp lệ. | BACKEND_PASS | test_grade_change_requests.py (resolve appeal/create grade version+1/audit); chưa E2E browser riêng |
| UC-33 | Quản trị Xuất Excel/PDF, dashboard và thống kê. | BACKEND_PASS | test_dashboard.py + test_scheduler_and_reports.py (dashboard 8 roles + CSV exports BOM/formula-escape); chưa xuất PDF native |
| UC-34 | Quản trị Audit, log bảo mật, backup, lưu trữ. | BACKEND_PASS | test_admin_pagination.py + admin-pagination-smoke.mjs + scripts/verify_backup_restore.py (pg_dump -Fc / pg_restore 57 bảng PASS) |
| UC-35 | Khoa Xuất danh sách DN, số lượng và kết quả TT. | BACKEND_PASS | test_scheduler_and_reports.py (GET /reports/internships.csv theo faculty scope) |
| UC-36 | Khoa Xem quá hạn tiến độ/tiến độ từng GVHD. | BACKEND_PASS | test_dashboard.py + test_scheduler_and_reports.py (GET /dashboard/FACULTY + /reports/thesis-progress.csv) |
| TC-01 | DN chưa liên kết đăng nhập / đăng tin Bị từ chối 403 hoặc không có account. | BACKEND_PASS | test_partnerships.py + test_postings.py (unlinked/non-ACTIVE enterprise bị 403) |
| TC-02 | DN ACTIVE đăng tin và đóng tuyển Đăng thành công, SV nhìn đúng tin. | BACKEND_PASS | test_postings.py |
| TC-03 | DN A xem CV của ứng viên tin DN B 403/404, audit truy cập bất thường. | BACKEND_PASS | test_applications.py + test_files.py |
| TC-04 | SV tự khai DN và nộp giấy tiếp nhận Khoa nhận hàng đợi xác minh. | BACKEND_PASS | test_external_requests.py + external-company-smoke.mjs |
| TC-05 | SV tự khai DN được duyệt Placement EXTERNAL được tạo; DN vẫn không có account. | BACKEND_PASS | test_external_requests.py + external-company-smoke.mjs |
| TC-06 | SV tự khai DN bị từ chối Không được tạo placement. | BACKEND_PASS | test_external_requests.py |
| TC-07 | SV được DN tuyển nhưng chưa xác nhận Chưa tạo placement ACTIVE. | BACKEND_PASS | test_application_flow.py (RESERVED chưa tạo ACTIVE placement) |
| TC-08 | SV đăng ký 2 nơi thực tập ACTIVE Giao dịch thứ hai bị 409 + DB unique. | BACKEND_PASS | test_application_flow.py + test_external_requests.py + test_placement_transfer.py |
| TC-09 | SV đang thực tập không nộp báo cáo tuần Không tồn tại deadline báo cáo TT tuần. | BACKEND_PASS | test_internship_submissions.py (chỉ có submission cuối kỳ, không có weekly report TT) |
| TC-10 | Nộp báo cáo TT thiếu phiếu DN Không cho thẩm định COMPLETED/GRADED. | BACKEND_PASS | test_internship_submissions.py + test_company_verification.py |
| TC-11 | Phiếu DN do SV tải lên chưa xác minh Chưa cho khóa điểm TT. | BACKEND_PASS | test_company_verification.py + test_internship_grade_approval.py + company-verification-smoke.mjs |
| TC-12 | SV nộp đủ 3 loại hồ sơ TT Khoa duyệt và chấm được. | BACKEND_PASS | test_internship_submissions.py + test_internship_grade_approval.py + internship-submission-smoke.mjs |
| TC-13 | SV đề xuất đề tài thiếu DOCX 422/400 theo schema. | BACKEND_PASS | test_thesis_proposals.py |
| TC-14 | GVHD yêu cầu sửa đề tài SV được sửa, lưu lịch sử version. | BACKEND_PASS | test_thesis_proposals.py |
| TC-15 | GVHD giao đề tài thay SV tự đề xuất Khoa chốt 1 assignment ACTIVE. | BACKEND_PASS | test_thesis_proposals.py |
| TC-16 | SV được gán hai đề tài cùng đợt Từ chối 409/unique partial index. | BACKEND_PASS | test_thesis_proposals.py |
| TC-17 | SV nộp báo cáo tuần với file hoặc GitHub Ghi đúng week_no, evidence, version. | BACKEND_PASS | test_thesis_weekly.py |
| TC-18 | SV gửi báo cáo tuần không minh chứng API từ chối submit. | BACKEND_PASS | test_thesis_weekly.py |
| TC-19 | GVHD yêu cầu sửa báo cáo tuần Sinh revision_requests; SV xem được nhận xét. | BACKEND_PASS | test_thesis_weekly.py |
| TC-20 | GVHD nhận bản sửa Giữ version cũ, thay bản current có audit. | BACKEND_PASS | test_thesis_weekly.py |
| TC-21 | SV không nộp tuần đúng hạn Đánh LATE/nhắc; không tự động trừ điểm. | BACKEND_PASS | test_thesis_weekly.py + test_scheduler_and_reports.py |
| TC-22 | Thiếu điểm 1 thành viên HĐ bắt buộc ĐATN INCOMPLETE; chưa xuất FINAL. | BACKEND_PASS | test_defenses.py + test_final_grades.py |
| TC-23 | Tính TT=8, GVHD=9, HĐ=7,5 ĐATN=8,10; tổng=8,06→8,1. | BACKEND_PASS | test_final_grades.py |
| TC-24 | Trọng số policy thay đổi sau khóa Bảng điểm cũ không tự đổi. | BACKEND_PASS | test_final_grades.py + test_internship_grade_approval.py |
| TC-25 | Sửa điểm đã LOCKED không qua phúc khảo Bị 403/409 và có log nếu thử. | BACKEND_PASS | test_final_grades.py + test_grade_change_requests.py |
| TC-26 | Phúc khảo hợp lệ Tạo bản grade version mới, lưu người duyệt. | BACKEND_PASS | test_grade_change_requests.py |
| TC-27 | SV tải CV bạn không liên quan 403/404. | BACKEND_PASS | test_files.py + test_student_cvs.py |
| TC-28 | Upload file .pdf.exe hoặc quá giới hạn Từ chối, không ghi storage READY. | BACKEND_PASS | test_files.py |
| TC-29 | Token hết hạn / refresh bị thu hồi 401, không còn quyền dữ liệu. | BACKEND_PASS | test_auth.py |
| TC-30 | Import Excel có student_code trùng Hiển thị preview lỗi, không commit nửa vời. | BACKEND_PASS | test_student_accounts.py + test_import_files.py |
| TC-31 | Sinh viên ACTIVE đăng nhập bằng mã SV/email và mật khẩu đúng 200, tạo phiên, đúng role và dashboard. | IN_PROGRESS | Còn thiếu testcase đầy đủ/E2E |
| TC-48 | Nhập file avatar giả MIME, quá dung lượng Bị chặn, không lưu tệp lạ như avatar hợp lệ. | TODO | Chưa triển khai/kiểm thử backend |
| TC-32 | Đăng nhập bằng email không có hoặc mật khẩu sai Cùng thông báo chung 401; không lộ email có tồn tại. | BACKEND_PASS | test_nonexistent_and_invited_have_same_login_error + test_wrong_password_persists_lockout |
| TC-33 | Tài khoản DN chưa liên kết/đình chỉ truy cập tuyển dụng Không được đăng tin/xem CV; quyền còn hiệu lực được kiểm server. | TODO | Chưa triển khai/kiểm thử backend |
| TC-34 | Người dùng đa vai trò chọn ngữ cảnh khác Không có hành động ngoài scopes được cấp. | TODO | Chưa triển khai/kiểm thử backend |
| TC-35 | Gửi forgot-password cho email tồn tại và không tồn tại 202 cùng nội dung, không trả token/đường dẫn. | TODO | Chưa triển khai/kiểm thử backend |
| TC-36 | Reset với token hợp lệ trước hạn Mật khẩu mới hoạt động, token đánh dấu used, session cũ bị revoke. | BACKEND_PASS | test_forgot_reset_smtp_real_one_time_and_revoke |
| TC-37 | Reset bằng token đã hết hạn hoặc đã dùng Bị từ chối, giữ nguyên mật khẩu. | BACKEND_PASS | test_expired_and_wrong_purpose_action_tokens_rejected + test_forgot_reset_smtp_real_one_time_and_revoke |
| TC-38 | Hai request reset đồng thời với cùng token Tối đa 1 request thành công trong transaction. | TODO | Chưa triển khai/kiểm thử backend |
| TC-39 | Tài khoản bị SUSPENDED thực hiện reset password Không mở khóa hoặc kích hoạt ngoài quy trình. | TODO | Chưa triển khai/kiểm thử backend |
| TC-40 | Sinh viên PATCH /me sửa phone và bio Lưu đúng hồ sơ của SV; có audit. | BACKEND_PASS | test_profile_whitelist_settings_and_no_virtual_fields + Edge profile-save |
| TC-41 | Sinh viên PATCH /me gán role=ADMIN hoặc sửa student_code 403/422 hoặc bỏ trường theo policy, dữ liệu gốc không đổi. | BACKEND_PASS | test_profile_whitelist_settings_and_no_virtual_fields (extra=forbid) |
| TC-42 | DN A PATCH /me hoặc GET session của DN B 403/404, không lộ thông tin. | IN_PROGRESS | Còn thiếu testcase đầy đủ/E2E |
| TC-43 | Đổi email chưa xác thực qua link mới Email đăng nhập cũ vẫn hoạt động; chưa thay email chính. | BACKEND_PASS | test_email_change_verifies_new_mailbox_and_revokes |
| TC-44 | Đổi mật khẩu sai current_password Không đổi hash, trả lỗi phù hợp. | TODO | Chưa triển khai/kiểm thử backend |
| TC-45 | Logout rồi dùng lại refresh token Không refresh được, yêu cầu đăng nhập lại. | TODO | Chưa triển khai/kiểm thử backend |
| TC-46 | Reuse refresh token sau rotation Phát hiện sử dụng lại, revoke session/family. | BACKEND_PASS | test_refresh_rotation_reuse_revokes_family |
| TC-47 | Đổi quyền quản trị khi người dùng đang đăng nhập Phiên cũ không còn quyền cao, backend trả 403. | BACKEND_PASS | test_role_status_and_authz_version_rechecked |
| TC-49 | Tạo 2 enrollment ACTIVE cùng offering/SV khác attempt_no 409 và partial unique chặn ngay tại DB | TODO | Chưa triển khai/kiểm thử backend |
| TC-86 | Import hai đợt có cùng mã SV Không tạo hai user; ghi enrollment theo offering đúng | BACKEND_PASS | test_second_offering_reuses_official_user_and_keeps_attempt_history |
| TC-50 | Học lại ở offering khác Tạo enrollment attempt mới; điểm kỳ cũ không đổi | TODO | Chưa triển khai/kiểm thử backend |
| TC-51 | Chốt một topic cho 2 SV trong cùng offering Giao dịch thứ hai 409; không tạo assignment | BACKEND_PASS | test_thesis_proposals.py |
| TC-52 | Chốt cùng topic vào offering khác Có thể tạo nếu khoa duyệt và topic thuộc offering đó/clone topic hợp lệ | BACKEND_PASS | test_thesis_proposals.py |
| TC-53 | Đổi báo cáo tuần lần 3 Bản cũ tồn tại, phiên bản mới current, tăng revision_no | BACKEND_PASS | test_thesis_weekly.py |
| TC-54 | GVHD duyệt bản không còn current 409 REVISION_OUTDATED | BACKEND_PASS | test_thesis_weekly.py |
| TC-55 | Nộp báo cáo sau deadline status SUBMITTED; is_late TRUE; không tự REJECTED | BACKEND_PASS | test_thesis_weekly.py |
| TC-56 | Báo cáo có evidence thuộc bản cũ Download/review đúng version, bản sửa không tráo file | BACKEND_PASS | test_thesis_weekly.py |
| TC-57 | Đề tài DOCX revision được phê duyệt Approval tham chiếu đúng proposal_version_id | BACKEND_PASS | test_thesis_proposals.py |
| TC-58 | Thay đề tài sau khi có điểm Bị chặn hoặc có quyết định đặc biệt + phiên bản/audit | BACKEND_PASS | test_thesis_proposals.py + test_final_grades.py |
| TC-59 | Khoa gán GVPB chính là GVHD 422/409, không tạo assignment phản biện | BACKEND_PASS | test_thesis_submissions_review.py |
| TC-60 | GVPB chưa phân truy cập đề tài 403/404; không cho xem file | BACKEND_PASS | test_thesis_submissions_review.py |
| TC-61 | GVPB yêu cầu sửa, SV nộp bản mới Bản GVPB đã nhận vẫn tồn tại; khoa thấy chuỗi đánh giá | BACKEND_PASS | test_thesis_submissions_review.py |
| TC-62 | GVPB NOT_READY nhưng khoa đồng ý cho bảo vệ Yêu cầu lý do override và người có quyền duyệt | BACKEND_PASS | test_thesis_submissions_review.py |
| TC-63 | Hai DN recruiter cùng nhận slot cuối Chỉ 1 RESERVED thành công; cái kia 409 | BACKEND_PASS | test_application_flow.py |
| TC-64 | RESERVED quá 72 giờ Scheduler EXPIRED, quota được giải phóng | BACKEND_PASS | test_scheduler_and_reports.py |
| TC-65 | SV DECLINED lời mời Không tạo placement; giải phóng quota | BACKEND_PASS | test_application_flow.py |
| TC-66 | DN liên kết EXPIRED giữa kỳ Không đăng tuyển/xem CV mới; placement cũ không bị xóa | BACKEND_PASS | test_partnerships.py + test_postings.py |
| TC-67 | DN đã hết liên kết nộp phiếu cho placement cũ Chỉ kênh trường xác minh đặc biệt, không mở role tuyển | BACKEND_PASS | test_company_evaluation_submit.py + test_company_verification.py |
| TC-68 | SV chưa APPROVED eligibility nộp đơn 403/409, giải thích lý do cho chính SV | BACKEND_PASS | test_applications.py |
| TC-69 | Đào tạo OVERRIDE eligibility Có reason, reviewer, timestamp và audit | BACKEND_PASS | test_eligibility_override_reason_and_student_ownership + test_eligibility_workflow.py + academic-smoke.mjs: CSV/XLSX API, UI PENDING→OVERRIDDEN→enrollment PASS |
| TC-70 | Upload file chưa SCANNED/READY vào CV 409 FILE_NOT_READY | BACKEND_PASS | test_student_cvs.py + test_files.py + student-cvs-smoke.mjs |
| TC-71 | API file trả object_key từ client đoán 403/404, không truy cập trực tiếp storage | BACKEND_PASS | test_files.py |
| TC-72 | Tạo lịch trùng phòng hoàn toàn/đè một phần 409 DEFENSE_TIME_CONFLICT | BACKEND_PASS | test_defenses.py (GiST ex_no_room_overlap) |
| TC-73 | Lịch sát nhau: kết thúc 9:00 bắt đầu 9:00 Được vì \[start,end) không chồng | BACKEND_PASS | test_defenses.py |
| TC-74 | Trùng thành viên hội đồng ở 2 phòng 409, không thể bỏ qua chỉ vì khác phòng | BACKEND_PASS | test_defenses.py |
| TC-75 | HĐ thay người do vắng Lưu member cũ, biên bản và lịch sử; không dùng điểm cũ không còn required | BACKEND_PASS | test_defenses.py |
| TC-76 | Vắng bảo vệ có giấy phép POSTPONED/ABSENT_EXCUSED; điểm HĐ NULL, không 0 | BACKEND_PASS | test_defenses.py + test_final_grades.py |
| TC-77 | Thiếu 1 phiếu hội đồng required INCOMPLETE; không tính/khóa | BACKEND_PASS | test_defenses.py + test_final_grades.py |
| TC-78 | Đăng điểm chưa LOCKED 409 GRADE_NOT_LOCKED | BACKEND_PASS | test_final_grades.py |
| TC-79 | Từ LOCKED sửa trực tiếp final_score 403/409; dữ liệu giữ nguyên | BACKEND_PASS | test_final_grades.py |
| TC-80 | Phúc khảo được duyệt Tạo grade version+1, old preserved, is_current chuyển nguyên tử | BACKEND_PASS | test_grade_change_requests.py |
| TC-81 | Áp dụng policy mới sau khóa Điểm đã khóa không thay đổi vì policy_snapshot | BACKEND_PASS | test_final_grades.py + test_internship_grade_approval.py |
| TC-82 | Làm tròn 8.05 bằng HALF_UP Giá trị hiển thị 8.1 theo policy, không dùng float nhị phân | BACKEND_PASS | test_final_grades.py + test_grade_appeals.py |
| TC-83 | Đăng xuất JWT vẫn còn 12 phút API phải trả 401 ngay vì sid revoked | BACKEND_PASS | test_login_me_logout_is_real_and_revokes_immediately |
| TC-84 | Tài khoản đổi role qua nhiều tab Access cũ không dùng quyền bị thu hồi | BACKEND_PASS | test_role_status_and_authz_version_rechecked (backend); UI multi-tab chưa E2E |
| TC-85 | DN A thử lấy CV DN B qua download 403/404, audit và signed URL không cấp | BACKEND_PASS | test_files.py + test_applications.py |
| TC-87 | Khoa đính chính TT đã APPROVED trước khi tính final grade Bản cũ giữ score/source, SUPERSEDED; bản mới APPROVED, CAS/audit/notification nguyên tử; chặn stale và final grade đã tính | BACKEND_PASS | test_internship_grade_approval.py + test_grade_approval_concurrency.py: quyền/scope, policy snapshot, history, guard final grade và 2 connection chỉ 1 correction commit |
| TC-88 | SV gửi phúc khảo thành phần đúng bảng điểm final hiện tại trong hạn Cần bản PUBLISHED/đúng chủ, ghi appeal + audit gắn grade version, chặn trùng theo grade_type | BACKEND_PASS | test_grade_appeals.py: owner, status/version, INTERNSHIP/THESIS/FINAL, cửa sổ policy, validation, duplicate và audit |
| TC-89 | SV xem bảng điểm chỉ của mình Chỉ trả current/history PUBLISHED, ẩn version CALCULATED, tính đạt theo điểm hiển thị đã làm tròn, kèm appeal; người khác không có dữ liệu và role sai bị 403 | BACKEND_PASS | test_grade_appeals.py::test_student_reads_own_published_grade_history_and_appeals, test_my_grades_requires_student_role, test_published_pass_status_uses_rounded_display_score |
