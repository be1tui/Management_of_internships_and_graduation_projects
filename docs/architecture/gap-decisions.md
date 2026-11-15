# Quyết định và khoảng trống triển khai

Ngày bắt đầu: 14/11/2026 (Asia/Bangkok). Ưu tiên: phụ lục E–I V1.2 → DA.sql → UI → adapters mock.

| ID | Hiện trạng/khác biệt | Quyết định | Trạng thái |
|---|---|---|---|
| G01 | Git main chưa có commit; tất cả tài liệu/frontend là untracked của người dùng | Chỉ stage file mới của phiên. Lưu SHA256 source, không gom nguồn người dùng vào commit. Nếu sửa file untracked, lưu patch có thể review riêng | Áp dụng |
| G02 | Không có backend, migration, Docker ở baseline | Triển khai modular monolith FastAPI sync, SQLAlchemy Session/request và PostgreSQL chuẩn; chưa có nghiệp vụ nào được nghiệm thu | Đang code thật |
| G03 | Docker CLI có, daemon không chạy; chỉ có PostgreSQL 18 host | Compose dùng PostgreSQL 17 theo yêu cầu. Test host dùng cluster PG18 riêng; không coi là PASS Docker/PG17 | Chờ kiểm Docker |
| G04 | Mock JWT/session/API đang hoạt động, điểm/KPI fake | Gỡ mock khỏi entry point khi nối auth; các route chưa triển khai phải lỗi thật, không trả 200 rỗng giả để che thiếu | Cần sửa FE |
| G05 | Settings tổng thể chỉ toast; không có table SQL | UI readonly có lý do, cấu hình qua env; chức năng này chưa nghiệm thu V1 nếu bắt buộc ghi cấu hình | UI placeholder |
| G06 | CV mặc định, thesis_deadline_notifications chưa có cột | Chưa tự thêm cột. Settings chỉ lưu trường SQL; xác định nhu cầu migration khi triển khai đầy đủ | Chưa triển khai |
| G07 | full_name, class/faculty/program labels không ở users | Read DTO JOIN profile; username chỉ là nhãn khi chưa có profile. Không lưu họ tên giả | Áp dụng |
| G08 | Enum frontend lệch CHECK SQL, field file_name thay file_id | SQL states chuẩn; upload bytes thật và file READY trước attach. Không nới constraint | Chưa triển khai |
| G09 | Advisor UI quyết định READY | Chỉ FACULTY theo scope quyết định; advisor chỉ đề nghị qua evaluation | Chưa triển khai |
| G10 | Import thiếu offering, account email thật, eligibility | Không tạo mẫu hoặc suy eligible từ GPA. Preview server, commit all-or-nothing, hồ sơ chính thức + decision | Chưa triển khai |
| G11 | SQL seed chỉ 8 role, không user | Bootstrap admin thủ công, password nhập ẩn; không seed app user | Áp dụng |
| G12 | Adoption DA.sql có thể khác schema/trigger | Chỉ chấp nhận schema so khớp manifest canonical từ DB chuẩn; lệch bất kỳ constraint/function/index phải dừng, không stamp mù | Đang code thật |
| G13 | Refresh rotation cần giữ hash cũ để phát hiện reuse | Dùng auth_sessions mỗi refresh là hàng mới cùng family_id, revoke hàng cũ ROTATED; reuse thu hồi toàn family; không thêm bảng | Dự kiến Phase 2 |
| G14 | SQL không có mail outbox, scanner | Không báo gửi/quét thành công nếu dịch vụ chưa có. Cần SMTP thật; upload giữ QUARANTINED cho đến scanner thực | Chưa triển khai |

Các ma trận sinh tĩnh là bằng chứng kiểm kê, không phải bằng chứng API/permission đã hoạt động. Mỗi lát cắt sẽ bổ sung test DB và nghiệm thu riêng.

## Cập nhật Phase 2A

- G04: đã gỡ mock khỏi entry point/runtime auth; file legacy chưa xóa vì nguồn người dùng untracked. Mọi route nghiệp vụ chưa triển khai hiện trả lỗi HTTP thật; không nhận nghiệm thu.
- G06: settings nhắc deadline riêng hiện readonly với giải thích, không gửi field ảo; cần quyết định migration khi phát triển notification scheduler. CV mặc định còn TODO.
- G13: đã dùng auth_sessions rows cùng family, row ROTATED giữ hash; reuse revoke toàn family, test PASS.
- G14: SMTP sync thực trong transaction; invite không commit khi gửi lỗi. Quên password giữ response điều kiện chống enumeration, token failed bị invalid và audit. Outbox/retry/MinIO scanner còn TODO.
- G15: khi bootstrap trực tiếp xác minh mailbox bằng quy trình vận hành ngoài hệ thống (operator chịu trách nhiệm); người dùng khác phải token invite được gửi thực.
- G16: admin users và audit API đã phân trang server; DataTable FE còn cần điều khiển pagination/search server, không coi màn hình dữ liệu lớn hoàn chỉnh.

## Cập nhật Phase 2B

- G10: import ghi danh đã có CSV/XLSX server PREVIEW → signed token → COMMIT, không tự tạo user/profile cho mã chưa tồn tại. Hồ sơ chính thức được cấp qua POST academic/students + SMTP invite. Bulk account import và UI danh mục/eligibility còn thiếu.
- G17: policy digits=1 đúng final_display_score NUMERIC(3,1) gốc; chưa tự mở số chữ số vượt schema. Trọng số dùng Decimal; không sửa nội dung policy cũ khi ban hành bản mới.
- G18: chưa có bảng import batches. Token preview stateless ký HMAC, hạn 10 phút, gắn user/authz_version/payload/source-state; commit revalidate có locks và atomic. Bản ghi ACTIVE được skip idempotent qua preview mới. Không stamp/seed hoặc thêm bảng để hợp thức dữ liệu mock.
- G19: ORM được phản chiếu lazy từ schema vật lý đủ 57 bảng; không generate schema bằng model/create_all. DTO auth whitelist tách khỏi DB; module nghiệp vụ tiếp tục bổ sung DTO typed/OpenAPI và contract tests. Chưa đủ model/schema/service/module cho toàn V1.
- G20: API catalogs/profiles hiện hỗ trợ CREATE/READ cần cho lát cắt, chưa đầy đủ UPDATE/archive/UI quản lý; không coi chữ CRUD trong lộ trình là đã hoàn tất toàn bộ.

## Cập nhật Docker runtime

- G03: Docker QA PG17/MinIO/API/web/Mailpit và restart/persistence đã PASS; backup/restore còn TODO.
- G21: PG18 thêm pg_constraint contype=n cho NOT NULL, PG17 chỉ attnotnull. Manifest canonical bỏ biểu diễn trùng này, vẫn kiểm flag attnotnull mọi cột. DDL không đổi.
- G22: registry MinIO cũ không tải được; build source official ghim RELEASE.2025-10-15T17-29-55Z theo [release chính thức](https://github.com/minio/minio/releases/tag/RELEASE.2025-10-15T17-29-55Z). Không dùng mirror không xác minh; dependency/security review dài hạn còn cần thực hiện.

## Cập nhật bulk tài khoản Phase2C

- G10: bulk SV chính thức hiện có JSON/CSV/XLSX + UI preview/commit; không lấy dữ liệu mẫu hay tạo account từ file ghi danh 3 cột. File tài khoản cần mã/họ tên/email/username + lớp đã có và nguồn được operator xác nhận/audit.
- G23: chưa có outbox bền vững. Import chỉ commit INVITED và không gửi mail; UI gửi lời mời bằng request riêng sau commit, theo từng user. Mỗi request trả sent chỉ khi SMTP nhận và transaction commit; lỗi gửi không ảnh hưởng tài khoản đã nhập. Không cần lưu plaintext action token/outbox giả hay thêm bảng giả.
- G24: exact identity đã tồn tại cùng lớp được skip, giữ status/role; mọi identity mâu thuẫn hoặc khác scope phải kiểm duyệt riêng. Không dùng bulk import như API sửa hồ sơ/đổi email/mở khóa/grant quyền.
- G25: bulk hiện dành STUDENT. Staff dùng invite/profile API trước đó; bulk staff/UI danh mục và quyền scope còn TODO, Phase2 chưa DONE.

## Cập nhật admin pagination Phase2D

- G16 đã xử lý cho AdminUsers/AdminAudit: server count/filter/sort/page và UI nhận meta; DataTable reusable có server mode. Những bảng nghiệp vụ chưa có API tiếp tục TODO.
- G26: CSV từ DataTable server chỉ xuất những record của trang hiện tại; UI và filename nêu rõ phạm vi này. Export đầy đủ theo quyền/filter là việc Phase7, không gắn nhãn “toàn bộ” cho tập con.
- G27: search literal ký tự %/_ thay wildcard; sort chọn từ allowlist cố định và UUID tie-breaker, không tiếp nhận tên cột SQL raw. Query role chỉ theo assignment còn thời hạn; 401/403 vẫn kiểm từ DB như cũ.

## Cập nhật eligibility Phase2E

- G28: điều kiện tham gia lấy từ quyết định học vụ chính thức, không suy từ GPA/credits. UI mới trong trang import, không thêm route/sidebar. CSV/XLSX header student_code,status,reason; chỉ import PENDING/APPROVED/REJECTED; OVERRIDDEN qua review có reason và approval_events. Nhập điều kiện không tạo user/enrollment.
- G29: GET eligibility nay phân trang server mặc định 25, meta COUNT/search/status/sort; adapter mới nhận envelope. Review cần đợt OPEN/ACTIVE và expected_status; sửa lỗi preview lộ hồ sơ khác khoa, ghi audit review và lịch sử từng quyết định import. Không đổi DDL/trigger.

## Cập nhật danh mục và kiểm tra đóng gói Phase2F

- G30: tạo/xem khoa/chương trình/lớp/học kỳ từ trang Đợt học phần bằng API đã có, tối thiểu UI để khởi tạo hệ thống rỗng. Không thêm route/sidebar. Sửa/xóa danh mục có dữ liệu liên quan, hồ sơ và quản lý quyền vẫn chưa triển khai đầy đủ.
- G31: lockfile working tree đã sửa từ trước phiên, thiếu platform packages khiến Docker npm ci FAIL. Giữ nguyên file người dùng. QA có script tạo build context riêng bằng lock HEAD; chỉ cho phép nếu root dependency và version/source/integrity package còn lại đều giống HEAD. Không đổi build production sang npm install, không nâng dependency ngầm. Cần sửa đồng bộ lock hiện tại trước deploy working tree; không gọi bản build lỗi là PASS.

## Cập nhật catalog Phase2G

- G32: edit giữ parent khoa/chương trình cố định, chỉ sửa mã/tên/khóa hoặc học kỳ chưa có đợt. Chuyển khoa/chương trình hoặc sửa mốc học kỳ đang có đợt cần luồng quyết định riêng, không âm thầm chuyển qua CRUD. Delete bảo vệ bằng FK gốc, không CASCADE. Reason + audit before/after + approval và revision snapshot bắt buộc, FOR UPDATE chặn ghi đè đồng thời.
- G33: concurrency test cần commit để kết nối khác nhìn thấy dữ liệu, trong khi approval/audit append-only không thể cleanup bằng DELETE. Dùng DB datn_catalog_concurrency riêng, actor vô hiệu hóa/session revoked/roles removed sau ca; giữ lịch sử như bằng chứng. Datn_tests/datn_adopt vẫn cô lập và rollback bình thường. Không áp dụng cleanup destructive hoặc nới trigger.

## Hồ sơ sinh viên Phase2H

- G34: TRAINING toàn trường/khoa có GET /academic/students phân trang/search/sort/filter theo lớp/account_status, DTO JOIN email/username/lớp/khoa và revision; không trả auth secrets. Grant riêng offering chỉ dùng nghiệp vụ offering, không cho sửa danh tính hoặc đọc toàn bộ hồ sơ khoa.
- G35: PATCH /academic/students/{id} hiện chỉ đính chính full_name chính thức với reason/revision/lock/audit/approval. Mã SV, lớp, email/tài khoản không nhận trong DTO; chuyển lớp/khoa/đổi danh tính cần luồng riêng để đồng bộ role/enrollment/history. Không tự cấp thêm quyền, eligibility hay enrollment từ đính chính tên.
- G36: danh sách hồ sơ trong trang import cho phép gửi lại lời mời INVITED sau reload bằng endpoint SMTP đã có; không phụ thuộc created_user_ids lưu tạm của bulk panel. Bulk commit invalidate academic-students. Không tạo seed hoặc giả sent khi server lỗi.

## Hồ sơ cán bộ Phase2I

- G37: sửa lỗi qualification của POST staff: active time của role + khoa của role và offering phải cùng phù hợp, user INVITED/ACTIVE. Revalidate khi ghi, không nhận candidate cũ làm bằng chứng quyền. Profile không cấp role và không kích hoạt account. Hồ sơ lịch sử vẫn đọc/sửa metadata bởi TRAINING đúng khoa, không dùng profile như role grant.
- G38: POST staff bắt buộc reason để có approval/audit; PATCH chỉ sửa tên/chức danh/chuyên môn/giới hạn có revision và reason, giữ mã/khoa cố định. Giới hạn hướng dẫn NULL=chưa xác định, 0 được giữ; bound INT32 theo SQL, không tự đặt quy chế tải hướng dẫn.
- G39: UI dùng candidate account đã được cấp quyền từ DB, có search/paging/count để không giấu tập con. Cấp account/role qua module quản trị là bước riêng còn cần UI đầy đủ; không tạo user demo cho dropdown hoặc grant quyền từ hồ sơ.

## Role lifecycle Phase2J

- G40: chỉ ADMIN không có faculty/offering scope được dùng API quản trị. Cấp/đổi thời hạn/thu hồi cần reason + revision, serialize cùng mutex account, revalidate dưới khóa và không cho tự sửa role của actor. Kiểm ít nhất một ADMIN ACTIVE hiện tại sau mutation; không coi đây là nghiệm thu tình huống mọi ADMIN cùng hết hạn trong tương lai.
- G41: granting STUDENT yêu cầu hồ sơ thật đúng khoa; source SV qua học vụ, generic invite không tạo STUDENT thiếu profile. ENTERPRISE không cấp/sửa/revoke qua generic roles; gắn quy trình partnership/member ở Phase4. Offering scope chuẩn hóa faculty và kiểm quan hệ; không nhận scope frontend như quyền actor.
- G42: thời hạn lưu trực tiếp user_roles, active_roles kiểm DB mỗi request; không cần job giả để kích hoạt/hết hạn. PATCH period thay cả cặp valid_from/valid_to nullable aware, end>start; không đổi code/scope qua PATCH. Revoke xóa assignment mutable, audit/approval snapshot giữ nguyên, authz bump + revoke session + notification cùng commit. Không thêm schema/hạ constraint.
- G43: editor lưu revision lúc bắt đầu sửa/confirm; polling metadata không được tự nâng revision của quyết định cũ. Browser test dùng API update thật xen vào và refetch, form cũ phải409. Scope/time summary trong modal và metadata lấy từ DB; invitation một role ban đầu, thêm role qua lifecycle. Account luôn INVITED/password NULL trước activation SMTP, không tự tạo profile/demo.

## File/CV Phase3A

- G44: chọn ClamAV thật, INSTREAM fail closed, private MinIO. READY chỉ sau kiểm parser và scanner trả OK với daily signature≤72 giờ. Scanner/network/storage lỗi là FAILED; FOUND là BLOCKED. Không dùng metadata giả hoặc bỏ scanner khi cấu hình thiếu. Chi tiết giới hạn/nguồn/pin digest ở phase3-files.md. Health nền DB/schema/storage không có nghĩa scanner đang sẵn sàng.
- G45: signed URL60 giây trỏ content API cùng origin; bind owner/session/authz/file/checksum, kiểm lại session/trạng thái và bytes khi tải. Không expose object_key hoặc host Docker, không ADMIN bypass file owner. Chưa cấp rộng cho DN/GVHD/hội đồng; triển khai cùng liên kết nghiệp vụ thật để tránh suy diễn quyền từ role. Nginx bỏ query khỏi access log và error log đường dẫn files; API không log URL/token.
- G46: SQL không có CV mặc định. Giữ nguyên schema, bỏ thao tác mặc định trên trang CV, chỉ lưu file_id/version/PRIVATE; tên/size/MIME JOINfiles. `is_default` TypeScript chỉ còn optional để legacy mocks compile, không trả giả từ backend. Chọn CV cụ thể khi ứng tuyển. Retry cùng file idempotent, profile lock serialize cấp version; test race connection độc lập còn cần.
- G47: FileUploadDropzone dùng FormData/progress thực và chỉ READY được chọn; FAILED quét lại được. FilePreview chỉ tải/xem bytes được server cấp, callers thiếu file_id bị khóa; chưa sửa toàn bộ payload form đề tài/báo cáo/biên bản trong Phase3A. Không coi component dùng chung đã thay là các workflow V1 tương ứng đã hoàn thành.

## Hồ sơ DN tự tìm Phase3B

- G48: dữ liệu work_mode/contact_position/consent chưa có cột trong DA.sql được lưu ở event EXTERNAL_SUBMITTED append-only và JOIN theo request; không thêm schema chỉ để khớp UI, không bịa consent ở hồ sơ legacy. Approval thiếu version/time consent hiện hành409. Phạm vi hiện tại là luồng external trước, không coi enterprise status ACTIVE mặc định đồng nghĩa đã có partnership/tài khoản.
- G49: bổ sung hồ sơ dùng request mới trỏ replaces_request_id trong event; request CHANGES_REQUESTED cũ WITHDRAWN cùng transaction nhưng giữ nguyên file, reviewer/reason/audit. Không viết đè bằng chứng quyết định cũ. Dedupe tax khóa theo mã; reuse chỉ identity khớp, không ghi đè enterprise. MST thiếu không tự merge theo phỏng đoán.
- G50: Khoa đúng scope phải START_VERIFYING rồi kết luận bằng reason/revision, APPROVE tạo EXTERNAL placement cùng audit/approval/notification; không cấp DN member hoặc quyền CV. File ACL chỉ mở exact evidencefile theo request/enrollment/khoa/offering, kiểm lại trên signed content request; không mở tất cả file cùng khoa. SQLgốc vẫn là ràng buộc cuối chống placement trùng/nguồn chưa approved.

## Hồ sơ cuối kỳ EXTERNAL Phase3C

- G51: DA.sql không có FK submission→company_evaluation. Ghi evaluation_id/previous_submission_id tại audit INTERNSHIP_SUBMITTED để mỗi version dùng đúng phiếu, không JOIN phiếu mới nhất theo timestamp. Mỗi bản bổ sung tạo submission/evaluation mới, giữ file/reviewer/reason của bản cũ. Không thêm cột vì có thể ghi event thật và JOIN.
- G52: SV nộp phiếu thì company_evaluations.score luôn NULL/PENDING, self_declared_score ở audit riêng kể cả0. VERIFIED hồ sơ không xác nhận phiếu/điểm hoặc tạo internship_grade. SV chỉ thấy TT từ final_grades.tt_score is_current/PUBLISHED, không thấy approved TT/company official score qua DTO tài liệu trước công bố. Tính điểm/phiếu xác minh/phê duyệt/correction vẫn cần workflow riêng.
- G53: scope enterprise/submitPARTNER chưa có quyền member/partnership đầy đủ nên fail closed403/409; không bật bằng role query hoặc giả dữ liệu. Faculty ACL chỉ report/evidence/signedfile gắn version qua entity thật và owner đúng enrollment; không cấp mọi file cùng khoa. UI grade control chưa mở, không success giả. Snapshot giữ từ lúc bắt đầu quyết định/form; review/nộp lại cần latest revision.

## Đối chiếu phiếu DN Phase4A

- G54: phiếu EXTERNAL đã gắn latest report VERIFIED được Khoa đối chiếu điểm/signer/reason thực với CAS phiếu+report. Không chuyển tự khai thành official score, không tự tạo TT. VERIFIED nguồn phiếu là terminal, sửa cần quy trình correction. CHANGES_REQUESTED giữ trường verifiedNULL, reviewer nằm approval/audit và mở report cho version bổ sung mới.
- G55: khi TT APPROVED hoặc final_grade đã CALCULATED/APPROVED/LOCKED/PUBLISHED, chặn mutation nguồn report/submission/evaluation. Không xóa/đổi lịch sử để sửa; correction sẽ cần quyết định riêng ở phase tiếp. Revision DTO SV tính sau khi che official score để không cung cấp fingerprint trực tiếp từ điểm chưa công bố. Không sửa DA.sql.

## Điểm TT nội bộ Phase4B

- G56: Khoa nhập điểm TT0..10 và căn cứ riêng từ hồ sơ/phiếu đã VERIFIED, không tự đồng nhất điểm DN hay bịa công thức rubric. Policy ACTIVE phải có hiệu lực và CAS riêng; audit/approval chụp snapshot thật vì internship_grades không có cộtpolicy/version. Pre-final correction dùng bản internship_grade mới, bản cũ giữ score/source và chuyển SUPERSEDED, audit/approval append-only; chỉ cho khi chưa có final_grade CALCULATED/APPROVED/LOCKED/PUBLISHED. Sau khi final grade bắt đầu tính phải qua grade_change_requests/version flow riêng. Chặn tài khoản tựphêduyệtđiểmcủamình khi kiêm STUDENT/FACULTY để tránh xung đột lợi ích, không ADMINbypass.
- G57: GET history điểm chỉFACULTYscope, reason/snapshot không gửiquanotificationSV. DTO SV chỉPUBLISHED snapshot, không approved TT. Phêduyệt không tựCOMPLETED/tạo final_grades thiếu nguồn. GradeAPI đọcbytes/checksum cácfile nguồn, không coi metadataREADY làđủ khiobject đã mất.
- G58: concurrency approval kiểm thật2connection/2actor, serialize theo enrollment/placement/offering, database unique/trigger làràngbuộccuối; archivegiữappend-onlydecision, actors/sessions/grants vôhiệu vàfilemetadataDELETED đểkhôngquảngcáofileREADYsaucleanupobject. Fixturedữliệu từAPIQA cóđổicodeunique, khôngcopy/seedruntime hoặc xóaaudit.
- G59: Phúc khảo final grade chỉ nhận bản hiện tại PUBLISHED của đúng SV; `grade_type` chọn thành phần INTERNSHIP/THESIS/FINAL. Thời hạn lấy từ `policy_snapshot.policy_json.appeal_window_days` (1–365 ngày tính từ `published_at`), thiếu cấu hình thì fail closed; API tạo policy nhận giá trị tùy chọn, form UI chưa đổi. Vì `grade_appeals` không có `grade_id`, liên kết phiên bản qua `approval_events.entity_version_id`; mỗi cặp grade version/grade_type chỉ có một yêu cầu, không sửa `final_grades`. Resolve và `grade_change_requests`/tạo version vẫn là lát cắt riêng.
