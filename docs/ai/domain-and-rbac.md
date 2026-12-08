# Nghiệp vụ và phân quyền — Phase 1

**Phạm vi đã xác nhận ngày 25/11/2026.** Chỉ QA bằng tài liệu tự tạo. Tất cả nghiệp vụ AI trên dữ liệu thật giữ OFF cho tới khi trường duyệt chính sách. Các giá trị dưới đây là quy tắc kỹ thuật cho fixture QA. Kết quả tương đồng chỉ hỗ trợ người xem đối chiếu đoạn văn. Khoa quyết định học vụ theo quy trình hiện hành.

## Đối tượng và giao dịch

Người dùng đã chốt cho QA ngày 25/11/2026: hai lượt nháp mỗi đồ án, hoàn lượt khi chưa có kết quả hữu dụng, GVPB chỉ xem đúng version trong thời gian phân công, recheck tối đa 50 bản và cách nhau 5 phút, verify mặc định theo hệ thống hiện tại, override tắt. Các lựa chọn kỹ thuật khác trong hồ sơ là thiết kế để triển khai và kiểm thử; việc áp dụng với dữ liệu thật cần quyết định riêng của trường.

Draft thuộc cặp (assignment, student), có file riêng; bản chính thức thuộc đúng thesis_submission_versions.id. Server dựng owner, faculty, offering từ assignment/enrollment và lấy report_file_id, SHA-256 từ version/files. File phải thuộc SV, READY, có scanned_at, đúng loại REPORT. Khi đọc lại phải xác minh bytes bằng checked_content. Draft không tạo version, không vào kho, không xuất hiện trong lịch sử của cán bộ. Hai file giống bytes vẫn là hai đối tượng có quyền độc lập.

Trong submit_thesis_final, sau insert version, trước commit hiện có, nếu đủ quyền xử lý và flag tự kiểm bật, tạo target, generation đầu, job check và job index khi có căn cứ làm nguồn. Lỗi ghi một phần buộc rollback toàn transaction. Nếu cha tắt hoặc policy thiếu, vẫn nộp theo luồng cũ; trạng thái hiển thị NOT_ENABLED/POLICY_BLOCKED. Sau commit, lỗi worker chỉ tác động trạng thái AI. Mỗi version có lịch sử riêng.

## Máy trạng thái và idempotency

| Sự kiện | Điều kiện và ghi nguyên tử |
|---|---|
| Precheck | SV của assignment ACTIVE, file đạt, còn trong cửa sổ QA (đến thesis_submission_deadline; thiếu deadline thì chặn precheck). Khóa quota theo assignment + owner. Cùng actor/action/key và cùng payload trả job trước; khác payload trả 409. Khi hợp lệ và còn lượt, thêm reservation RESERVED và job QUEUED trong cùng transaction. Hai request đồng thời ở lượt cuối chỉ một request mới được giữ chỗ. |
| Quota | Giới hạn QA 2 mỗi assignment, còn lại = limit − RESERVED − CHARGED. Có report dùng được (kể cả PARTIAL với lexical hợp lệ) thì RESERVED → CHARGED. Hủy trước report hoặc lỗi hệ thống, gồm PARTIAL không có tỷ lệ hữu dụng, thì RESERVED → RELEASED. PARTIAL rỗng được giữ trong lịch sử cùng lý do. Request invalid không tạo reservation; rate limit theo actor/assignment. Finalize lại không settle hai lần. |
| Claim/retry | QUEUED → RUNNING bằng FOR UPDATE SKIP LOCKED, sort priority DESC, next_run_at, id. Commit lease mới rồi xử lý ngoài transaction. QA dùng heartbeat 10s, lease 60s, tối đa 3 claim; lỗi kết nối tạm thời requeue khi còn lượt, backoff 10s/30s. Timeout dependency 10 phút kết thúc bằng mã lỗi có thể chẩn đoán. Sai checksum/định dạng/quyền xử lý là lỗi vĩnh viễn cho attempt. |
| Hoàn tất | RUNNING → SUCCEEDED, PARTIAL, FAILED hoặc CANCELLED. Trong một transaction kiểm lease token + expiry bằng giờ DB, policy, file, nguồn và revision, ghi matches/report, trạng thái terminal, settlement. Reaper khóa job hết lease, đổi token trước khi requeue hoặc fail; worker cũ mất quyền heartbeat, publish và settle. Khi retry nội bộ còn chạy, reservation vẫn RESERVED. |
| Retry vận hành | Chỉ job lỗi transient được phép theo quyền. Nếu đã terminal và hoàn quota draft, yêu cầu precheck mới đi qua quota; endpoint vận hành không hồi sinh draft đã hoàn. Với job chính thức, retry có audit cùng generation và checksum/config, chỉ khi chưa có report và trong budget phục hồi được duyệt. Recheck là request/generation mới. |
| Recheck | Chỉ FACULTY đúng scope, version chính thức, lý do bắt buộc. Tối đa 50 item, cooldown 300s theo version + scope; khóa target theo ID tăng, trả kết quả từng item. Generation tăng dưới row lock, latest attempt theo generation lớn nhất, latest usable theo generation lớn nhất có report dùng được. Giữ cả report đang có kết luận riêng. Attempt cũ về muộn không thay pointer mới; recheck fail giữ report trước. |
| Tắt flag/hủy | Dừng producer và claim AI mới. Worker đang chạy tái kiểm quyền khi publish; hủy an toàn nếu mất quyền, settle draft theo kết quả thực. Dọn dữ liệu đã được phép và revoke vẫn hoạt động. Khi bật lại phải đánh giá policy của job chờ trước khi claim. |

## Kho và đối soát

INDEX_DOCUMENT chuẩn bị index staging theo revision riêng; PENDING → INDEXING → READY/PARTIAL/FAILED. QA chỉ publish READY. REVOKED/expired loại khỏi truy vấn ngay. CHECK_SIMILARITY phụ thuộc index cần cho target, draft dùng artifact tạm. Khi thiếu quyền làm nguồn, vẫn có thể check target nếu được phép xử lý riêng. Hai CHECK độc lập, không đợi nhau.

Phạm vi gồm ACTIVE_WITHIN_OFFERING và CORPUS_HISTORICAL trong khoa đã duyệt. Loại chính version, toàn assignment, bài cùng SV cùng đợt, tài liệu ngoài scope/hết hạn/thu hồi. Khi B nộp v2, QA giữ v1 đã được phép đến khi publish v2 nguyên tử; ghi số pending và coverage. Nguồn historical cần phê duyệt riêng. Publish/supersede/revoke/expiry thay tập nguồn tăng revision theo scope trong cùng transaction. Hết hạn theo đồng hồ bị lọc ngay cả khi cleanup trễ.

A/B nộp đồng thời: check A chụp revision R, index B publish R+1 thì report A thành STALE kể cả finalize sau B. Snapshot lưu membership và checksum/index revision, so với revision hiện tại mỗi lần đọc/verify, đồng thời so hạn gần nhất của membership. Khi revoke giữa check và finalize, bỏ kết quả staging bị ảnh hưởng, chạy lại từ snapshot hợp lệ trong budget; hết budget trả PARTIAL với tỷ lệ null và cảnh báo. Mọi recheck cuối đợt do Khoa kích hoạt sau deadline, trả pending/failed trước khi chốt; scheduler OFF. Key (offering, revision-set, version) chống enqueue lặp. Nộp muộn làm lượt cũ stale.

## Ma trận quyền tại thời điểm request

| Role | Điều kiện, dữ liệu và thao tác cho QA |
|---|---|
| STUDENT | Đúng enrollment.student_id. Precheck/quota riêng; đọc các version của mình, đoạn target và nhãn nguồn riêng từng report. Viết STUDENT_EXPLANATION cho báo cáo chính thức. Không nhận excerpt, ID, file, vị trí hay tên nguồn. |
| ADVISOR | Role còn hạn và advisor_id hiện hành. Hồ sơ chính thức, ADVISOR_COMMENT. Excerpt nguồn chỉ khi policy cho phép cả nguồn lẫn người xem; mặc định ẩn. |
| REVIEWER | Đúng reviewer_id, submission_version_id và trạng thái ASSIGNED/IN_REVIEW. Chỉ target + nhãn nguồn ẩn danh và REVIEWER_COMMENT. COMPLETED/CANCELLED hoặc đổi phân công chặn request mới. Không kế thừa predicate đọc toàn assignment ở hệ thống cũ. |
| FACULTY | faculty_scope khớp khoa/đợt; thêm kiểm quyền nguồn riêng. Quản lý seed, revoke, recheck, đối soát, job lỗi trong scope, FACULTY_CONCLUSION và export. Chỉ đọc bản chính thức. |
| PANEL | Chỉ DTO tóm tắt của version đã gắn phiên bảo vệ, thành viên active và lịch có hiệu lực. defense_schedules chỉ lưu assignment_id. Thiếu binding schedule/version xác nhận phía server thì từ chối; không dùng current_version_id thay thế. |
| TRAINING | Thống kê tổng hợp trong scope. Áp ngưỡng nhóm/suppression và hạn chế tổ hợp filter đã duyệt; thiếu policy thì tắt thống kê. |
| ADMIN | Health, queue và lỗi đã lọc, CLI/maintenance theo ủy quyền. Không trả nội dung report/match/draft, không có quyền học vụ. |
| ENTERPRISE | Từ chối tất cả action AI (403). Quyền xem CV riêng trong hệ thống cũ không áp dụng cho AI. |

Kiểm Principal/active_roles và scope đối tượng cho từng endpoint, list, poll, export và CLI. Dùng projection theo một vai trò hợp lệ cho hành động; khi đa vai trò, server xác thực vai trò sử dụng, không hợp nhất các trường nhạy cảm giữa hai scope. Scope từ query chỉ thu hẹp quyền. Trả 404 cho đối tượng ngoài scope để tránh lộ tồn tại. UI xóa cache khi đổi session/vai trò.

## Nhận xét, kết luận và bước verify

Review append-only theo report + version; actor/role do server gán. Đính chính bằng supersedes cùng loại và cùng report, chống hai bản thay thế đồng thời. Chỉ Khoa ghi kết luận. PENDING_REVIEW trước kết luận; REVIEWED khi kết luận hiện hành trỏ đúng report còn fresh; NEEDS_REVIEW khi report mới hoặc nguồn/revision thay đổi. Giữ kết luận trước để kiểm toán. Không tự đổi điểm, eligibility hay trạng thái VERIFIED.

QA mặc định AI_REQUIRE_REVIEW_BEFORE_VERIFY=false. Khi thử gate ON, chỉ quyết định VERIFIED cần expected_version_id, expected_report_id, generation và revision khớp. Khóa submission, target và các scope revision theo thứ tự chung với finalize/recheck, đọc lại current version, latest attempt, report đầy đủ/fresh và kết luận hiện hành. Thiếu, pending, failed, partial, stale, không có nguồn hoặc snapshot màn hình cũ → 409 kèm lý do và thao tác tải lại/yêu cầu xử lý. CHANGES_REQUESTED vẫn theo luồng cũ. Override OFF; nếu trường duyệt thì cần quyền riêng, lý do và audit trước commit. Không mở lại hồ sơ đã VERIFIED do recheck. Với gate OFF, payload cũ chỉ gồm decision/reason vẫn hợp lệ.

Bằng chứng phải có trước khi mở tính năng gồm tranh chấp quota, replay khác payload, role thu hồi khi poll/export, GVPB v1 bị từ chối v2, report về muộn, verify đồng thời nộp lại/revoke và rollback tại mọi bước ghi. Xem [contract và ERD](database-and-api.md).
