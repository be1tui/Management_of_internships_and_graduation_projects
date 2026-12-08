# Quyền xử lý, vòng đời và mô hình đe dọa

## Quyết định áp dụng

Ngày 25/11/2026 người dùng chọn chỉ QA bằng tài liệu tự tạo và giữ toàn bộ nghiệp vụ AI trên dữ liệu thật ở OFF cho đến khi trường phê duyệt. Môi trường QA dùng project datn-qa và bucket test riêng, ghi provenance/giấy phép của fixture. API không nhận cờ “synthetic” từ client làm căn cứ xử lý. Khi triển khai, flag cha mặc định false, QA allowlist môi trường + manifest fixture + checksum; thiếu một điều kiện thì chặn enqueue/index/export. Hệ thống học vụ tiếp tục nộp và duyệt theo contract hiện tại.

Phase 8 hỗ trợ tệp SHA-256 cục bộ do người vận hành cấu hình cho QA khi danh sách lớn vượt giới hạn biến môi trường. Ứng dụng kiểm định dạng và kích thước tệp, thời hạn, checksum và nhận dạng database QA. Chỉ dùng một nguồn cấu hình trong mỗi tiến trình. API không nhận đường dẫn allowlist từ client. [Runbook QA](runbook.md).

Mỗi policy revision phải xác định người phê duyệt, căn cứ cho **xử lý target** và **publish nguồn** riêng biệt, phạm vi khoa/đợt, phân loại mật, quyền excerpt, thời điểm có hiệu lực/hết hạn, cơ chế thu hồi và lịch retention. Không suy ra consent từ việc nộp bài. Khi policy hết hiệu lực, chặn đọc/phát hành liên quan, kể cả job đang chạy. Quyền học vụ và quyền sử dụng làm nguồn được tra lại độc lập. Gemini, web search, telemetry chứa văn bản, embedding và OCR bên ngoài đều OFF.

| Tài sản | Ai cần truy cập | Thu hồi, hết hạn, phục hồi |
|---|---|---|
| File học vụ gốc, file seed | File service theo owner/scope; worker bằng service account chỉ trên file_id đã được ủy quyền | AI ngừng sử dụng và dọn bản sao phái sinh. Dữ liệu public/MinIO học vụ do quy trình học vụ quản lý. |
| Draft, text tạm, normalized/token map, staging, cache/temp | Worker riêng hoặc SV với DTO kết quả draft | TTL ngắn do policy quy định; hủy, timeout, crash phải dọn temp và chạy sweeper. Draft không chuyển thành nguồn. QA dọn artifact theo run_id sau kiểm thử. |
| Chunk, fingerprint, snapshot/membership, embedding tương lai | Worker/index và dịch vụ đối chiếu trong scope | Revoke lập tức tăng revision, loại khỏi tìm kiếm; purge nội dung, mapping và cache theo batch, dry-run trước apply. |
| Report, excerpt, review, export | Theo role và đúng version; tác giả review và Khoa theo action | Thu hồi nguồn phải redact cả excerpt lẫn trường có thể suy danh tính; hạn chế báo cáo/tổng hợp nếu tỷ lệ/metadata có thể suy ngược. Hiện trạng thái cần xem lại. Review đính chính append-only; xóa theo retention có quyền quản trị và audit. |
| Log, audit, backup | ADMIN metadata tối thiểu; restore theo ủy quyền | Thu hồi có sổ tombstone riêng được bảo vệ. Sau restore áp lại tombstone và policy hiện hành trước khi phục vụ; diễn tập bằng fixture revoke trước/sau thời điểm backup. |

Thời hạn của từng dòng, kể cả file seed, reviews, bản export đã tải, log và backup, **chưa được trường phê duyệt**. Không hứa thu hồi được bản tải về thiết bị bên ngoài; giới hạn người nhận, thêm thời điểm/phạm vi và audit export. QA tạo export theo request, không lưu public URL. Với dữ liệu thật, thiếu lịch retention hoặc quy trình xử lý bản sao là điều kiện chặn. CLI dự kiến backfill_ai_corpus, purge_expired_ai_documents mặc định dry-run, yêu cầu scope/batch, quyền, explicit apply; reconcile_ai_offering theo [quy trình nghiệp vụ](domain-and-rbac.md). Cleanup có checkpoint, idempotent, số lượng và mã lý do, không log text.

## Threat model và case nghiệm thu

Ánh xạ flag mục tiêu theo master v7.0: AI_PLAGIARISM_ENABLED=false. AUTO_CHECK_ON_SUBMIT và STUDENT_PRECHECK_ENABLED chỉ có thể có hiệu lực khi flag cha bật trong QA, target thuộc allowlist và có policy tương ứng. AI_AUTO_RECONCILE_ENABLED, AI_REQUIRE_REVIEW_BEFORE_VERIFY và AI_EXCLUDE_QUOTED_CITATIONS mặc định false. AI_SEMANTIC_ENABLED, AI_OCR_ENABLED, AI_LEGACY_DOC_ENABLED, AI_LLM_ENABLED, AI_WEB_SEARCH_ENABLED đều false. Ưu tiên đồng hồ PostgreSQL để kiểm hạn/quota, ghi metrics queue depth/age, lease hết hạn, latency từng stage, coverage và mã lỗi. Không dùng label metric theo SV/tài liệu.

| Biên tin cậy / rủi ro | Kiểm soát thiết kế | Bằng chứng phải chạy bằng fixture |
|---|---|---|
| Browser → API, IDOR chéo SV/khoa/version | Xác thực session, authz_version và phân công hiện hành; chặn trước lấy chi tiết, allowlist DTO trên server kể cả errors/counts | Tám role × list/detail/poll/export/action; đổi role, hủy phân công khi request đang chạy; GVPB v1 không nhận v2. |
| DTO, thống kê và export lộ nguồn | Nhãn ngẫu nhiên ổn định chỉ trong từng report. Bỏ tên SV/file, title nhạy cảm, IDs, URL, hash, source offset và excerpt nếu không được phép. Cấm join xuyên report bằng nhãn. TRAINING QA chỉ cohort định trước tối thiểu 10 SV, suppress nhóm nhỏ và tổng phụ có thể suy qua phép trừ; chặn truy vấn lát cắt chồng lặp tùy ý. Production chờ duyệt. | So schema mọi role, tìm trường rò trong JSON/CSV/PDF, query filter/count nhóm 1 và truy vấn sai khác. |
| Worker → file/MinIO, file giả hoặc thay bytes | Ràng buộc owner/scope, READY + scanned_at, đối chiếu checksum target và checked_content; từ chối DELETED. Service account đọc hạn chế, không nhận URL/path. Không cấp credentials storage cho subprocess parser. | File chưa quét, owner khác, bytes đổi, storage lỗi → mã lỗi phù hợp, không tạo report dùng được. |
| Parser xử lý tài liệu không tin cậy | Cô lập non-root, input chỉ đọc, cấm mạng/macro/external resource, cgroup RAM/CPU, giới hạn ZIP, temp và wall-clock. Không render HTML trong API. | Fixture PDF/DOCX invalid/encrypted/unsupported/oversized, verify fail closed, budget/timeout, không phát sinh kết nối mạng. |
| Concurrent publish/revoke và backup cũ | Khóa scope/revision khi finalize, kiểm expiry và quyền nguồn lại tại read/export. Đăng ký revoke trước purge. Dừng phục vụ khi tombstone chưa được replay sau restore. | Revoke trước, trong, sau finalize/export; không xuất bằng chứng thu hồi, report cũ stale; restore QA không hồi sinh dữ liệu bị cấm. |
| Bùng quota/queue, worker cũ publish | Idempotency, quota ledger, cooldown, giới hạn batch/rate, lease/fencing và transaction ngắn. QA lấy ngưỡng tải từ profile; khi đầy từ chối trước reserve. | Duplicate/cạnh tranh, claim đồng thời, hết lease, restart, thử finalize bằng token cũ. |
| False match do fingerprint collision hoặc văn bản chung | Xác minh token thật, bộ negative cùng chủ đề, denominator rõ và lưu coverage. | Collision chủ động trong unit, nhiều nguồn overlap, token ít và no corpus. |
| XSS/CSV formula và log/ticket | Escape theo output; JSX text, CSV quoting + neutralize leading =,+,-,@ và tiền tố control/whitespace; font PDF có license, không mở tài nguyên từ xa. Request log chỉ mã lỗi, request ID, latency; không log query ticket, payload, checksum, excerpt hay secret. | Kiểm raw export và DOM, log redaction, tách quyền metadata. |
| Provider/web, SSRF, prompt injection | MVP offline, không trao tools/DB/file cho model. Mở rộng cần ủy quyền, phân loại dữ liệu, egress allowlist, quota, schema output, timeout, circuit breaker. | Kiểm egress bị chặn khi flag OFF; chỉ nghiệm thu provider bằng synthetic smoke test được duyệt ở phase mở rộng. |

Runbook tương lai phải có thử revoke và restore trên QA, dry-run cleanup, đối soát cuối đợt và rollback bằng flag. Trước nghiệm thu thực tế, người phụ trách dữ liệu, học vụ và vận hành cần ghi nhận policy revision, phạm vi và người phê duyệt. Không có phê duyệt nào của trường được ghi nhận ở Phase 1.
