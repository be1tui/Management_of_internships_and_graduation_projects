# Phase 4 — Đối chiếu lexical và benchmark

**25/11/2026 · PASS ở phạm vi tham chiếu Phase 4.** Thử tải mở rộng 10.000 tài liệu trên index trong RAM ghi FAIL do OOM. Nhánh feat/ai-plagiarism-detection, base 6d617e420f97baf8d4f996080cb4647c639c984b. Phase 3 qua cổng phục hồi QA bằng Alembic rồi pg_restore data-only, kèm replay thu hồi. [Bằng chứng bổ sung Phase 3](phase-03.md)

## 1. Phạm vi triển khai

- Băm shingle 5 token bằng BLAKE2b 8 byte, byte order big-endian, winnowing window 4, ưu tiên cực tiểu phải nhất. Chuyển sang signed BIGINT để lưu fingerprint. Kênh dấu và bỏ dấu dùng chung hệ vị trí toàn cục.
- Truy hồi theo chunk, có thứ tự ổn định và giới hạn ứng viên. Backend PostgreSQL lọc đúng membership theo snapshot/index revision, dùng phép overlap mảng fingerprint trên cột có GIN, giới hạn ứng viên và ngân sách truy vấn. Phạm vi chính xác truy hồi ở SQL là các chunk đã materialize được. So kết quả snapshot trước khi đọc ứng viên và trả lỗi khi stale hoặc nguồn đã bị thu hồi. Alignment thực hiện ngoài giao dịch truy hồi.
- EXACT xác minh token có dấu rồi mở rộng chuỗi liên tục. NEAR_EXACT căn chỉnh cục bộ trong dải ±8, match +2, mismatch −1, gap −2, gap liên tiếp tối đa 3. Một căn chỉnh phải đủ 12 token ở mỗi phía, 10 cặp khớp và tỷ lệ edit trên đường căn chỉnh tối đa 20%. Dùng đường căn chỉnh thắng theo score, không giải bài toán Levenshtein đầy đủ qua tất cả cửa sổ. Chỉ các cặp token đã xác minh đóng góp vào điểm.
- Score tính union theo vị trí token trên target, giữ bằng chứng từng nguồn. Khi không có văn bản đủ điều kiện hoặc kho usable, tỷ lệ là null. 0% dùng khi đối chiếu thực hiện trên phạm vi hợp lệ và không có match. Truncation và nguồn pending hoặc lỗi được phản ánh trong trạng thái.
- Phạm vi gồm module lexical, đường đọc PostgreSQL đã giới hạn và script đánh giá fixture. Queue, worker và API thuộc phase riêng. Dữ liệu thật duy trì OFF. Schema ở 0002_ai_corpus.

## 2. Chất lượng đo thực tế

Hồ sơ lexical-v1 và tokenizer unicode-orthographic-v1. Fixture là văn bản tự tạo từ từ vựng tiếng Việt trong bốn chủ đề, với đoạn sao chép, sửa có kiểm soát và vị trí gán nhãn trực tiếp lúc sinh tài liệu. Cả bốn nhóm dùng cùng nguyên tắc position. Từ được tổ hợp ngẫu nhiên để tái hiện, vì vậy kết quả chỉ mô tả tập tổng hợp. Tuning seed 1701 có 120 nhóm nguồn. Held-out seed 1702 có 400 nhóm nguồn khác ID và bản gốc, 100 mẫu mỗi nhóm. Tất cả tài liệu nguồn của một split nằm trong index của chính split.

Trước khi chạy held-out, SHA-256 mã lexical là C20A216FE6D6DDBE6C1B4A7AA81262175BA05073806015D6318E9A800752A6C0 và evaluator là 35E2F28ED6B627CDD85E3DAAF08AE69A2208FBDBF6B1D445A5BC92AF343D1FA5. Hash manifest tuning 21de0383391974a79e510b68857b7c3087bbee4ef30ab9ef0ce544c2be991f78 và held-out cf71ace8896d30d13c1d6cb2ee88bb404a422d9ba14ecd04309ec48b70277a45. Giữ ngưỡng sau lần mở held-out.

| Chỉ tiêu | Kết quả held-out | Gate |
|---|---|---|
| Exact recall theo token | TP 3.153, FN 0, FP 9. Recall 100%. | ≥95%, PASS |
| Near-exact micro F1 | TP 4.340, FP 9, FN 0. F1 99,8964%. | ≥85%, PASS |
| Same-topic FPR | 0/100 mẫu báo trùng, 0 FP token. Mỗi target được đối chiếu với cả index. | ≤5%, PASS |
| Unrelated FPR | 0/100 mẫu báo trùng. | Đã đo |
| Recall@1/5/20 | 200/200 ở cả ba mức. | Đã đo |
| Gán nguồn và phát hiện đoạn | 200/200 đoạn ghép đúng nguồn. Theo ghép một-một IoU ≥0,5, có thêm 101 evidence không ghép được. | Đã đo |
| Sai số tuyệt đối trung bình | 0,0636 điểm phần trăm trên 400 target. | Đã đo |

Khoảng tin cậy bootstrap theo source group và confusion counts được lưu trong JSON. Bootstrap thực nghiệm FPR suy biến vì held-out ghi nhận 0 lỗi. Tuning có một mẫu cùng chủ đề báo trùng trên 30 mẫu, nên kết quả 0/100 không chứng minh rủi ro bằng không. Số evidence không ghép theo quy tắc một-một bao gồm các đoạn exact con trong vùng near và cho thấy cần đánh giá độ gọn của evidence khi tích hợp UI. [Tuning](phase-04-tuning.json) · [Held-out](phase-04-held-out.json)

## 3. Hiệu năng

Phép đo chính trong Docker Desktop Linux trên host Intel64 Family 6 Model 154 Stepping 3. Container giới hạn 2 vCPU, memory và memory-swap đều 512.000.000 byte. Image manifest d55d5be9a220b2700e1d669544f496f139fafb1b1c81164a5a63f6f33a1a5c61. Mỗi tài liệu nguồn có 72 token, target đã chuẩn hóa gồm 100 block đại diện 100 trang, 50.000 token, 300 chunk. Concurrency 1, 20 warm runs cho mỗi lượt chạy thành công. Đo riêng thời gian chuẩn bị index nguồn, lượt đầu trên index đã dựng và thời gian check trong bộ nhớ. Peak RSS bao gồm cả phần dựng index.

| Kho | p50 | p95 | Max | Peak RSS | Gate |
|---|---:|---:|---:|---:|---|
| 1.000 tài liệu, 72.000 token nguồn | 0,556 s | 0,642 s | 0,644 s | 239.620.096 byte | PASS theo phạm vi engine đã chốt |
| 100 tài liệu, 7.200 token nguồn | 0,503 s | 0,552 s | 0,554 s | 132.939.776 byte | Đã đo |
| 10.000 tài liệu, 720.000 token nguồn | — | — | — | Container chạm giới hạn | FAIL khi thử tải mở rộng |

Lượt 1.000 tài liệu có check đầu 0,596 s, dựng index 1,103 s và 100 cặp chunk ứng viên. Ở 10.000 tài liệu, Docker ghi `ExitCode=137` và `OOMKilled=true`. Index tham chiếu giữ toàn bộ biểu diễn corpus trong RAM. Để xác minh quy mô này trên đường PostgreSQL, cần benchmark truy hồi theo snapshot với giới hạn vật liệu ứng viên và corpus đã index. [JSON 100 tài liệu](phase-04-perf-100.json) · [JSON 1.000 tài liệu](phase-04-perf-1000.json)

Cấu hình tham chiếu engine không đo upload, parse PDF/DOCX, PostgreSQL retrieval ở quy mô lớn, ghi report, export hoặc hàng đợi. Gate end-to-end 100 trang ≤15 giây và peak worker ≤512 MB được kiểm theo benchmark Phase 8. Đường PostgreSQL có test fixture thật, chưa có benchmark ở 1.000/10.000 nguồn.

## 4. Lệnh đã chạy và nghiệm thu

| Lệnh | Exit | Kết quả |
|---|---:|---|
| python -X utf8 -m scripts.evaluate_plagiarism --split tuning (backend) | 0 | 120 source group và 4 gate công cụ đạt. |
| python -X utf8 -m scripts.evaluate_plagiarism --split held-out (backend) | 0 | 400 source group và 4 gate công cụ đạt. |
| docker build -t datn-ai-lexical:phase4 backend | 0 | Image Linux có lockfile DATN. |
| docker run --rm --network=none --cpus=2 --memory=512000000 --memory-swap=512000000 datn-ai-lexical:phase4 python -X utf8 -m scripts.evaluate_plagiarism --performance 1000 --repeats 20 | 0 | PASS engine benchmark. |
| pytest unit lexical | 1 rồi 0 | Lượt đầu 10/11 vì fixture mô tả có substitution nhưng mới có insertion/deletion. Bổ sung substitution thật và giữ assertion. 11/11 đạt sau sửa. |
| QA regression theo lệnh dưới | 0 | 73 passed, 0 failed/skip, 1 cảnh báo TestClient, 32,69 giây. |
| QA chạy lại test_stage_publish_snapshot_and_revoke sau khi chuyển chuẩn bị target ra ngoài giao dịch | 0 | 1 passed, 2,56 giây. Xác minh ứng viên PostgreSQL, exact 100% và lỗi khi snapshot stale. |
| Cùng lệnh Docker benchmark với --performance 100 | 0 | Đã đo đủ 20 warm runs. |
| Cùng lệnh Docker benchmark với --performance 10000, lần xác minh giữ container để inspect | 137 | OOMKilled=true. Đã dọn container đo. |
| Ruff check, Ruff format --check, npm.cmd run lint, npm.cmd run build, npm.cmd test | 0 từng lệnh | 8 test frontend đạt. Build còn cảnh báo chunk như baseline. |

    $env:DATN_AI_PARSER_QA='1'
    backend/.venv/Scripts/python.exe -X utf8 scripts/run_qa_tests.py tests/test_ai_lexical.py tests/test_ai_corpus.py tests/test_ai_parser.py tests/test_ai_parser_qa.py tests/test_files.py tests/test_thesis_submissions_review.py tests/test_thesis_weekly.py tests/test_thesis_proposals.py tests/test_foundation.py --tb=short -p no:cacheprovider

## 5. Giới hạn và Git

P2. Căn chỉnh trên ứng viên PostgreSQL chỉ nhìn phần cửa sổ source đã tải. Vị trí trùng được hợp nhất khi tính score, nhưng bằng chứng ở biên chunk có thể bị tách nhiều đoạn. Số cặp PostgreSQL là số đã materialize, cờ truncation báo phần chưa kiểm, chưa có tổng chính xác khi query cắt. Thử lại ở Phase 8 trên corpus lớn và văn bản diễn đạt tự nhiên hơn. Kết quả benchmark engine không thay cho hiệu năng worker.

P2. Source QA ở Phase 3 chưa lưu fingerprint trước commit này. Chỉ mục cần staging/publish revision mới trước khi đối chiếu các source cũ như vậy. QA probe cuối Phase 3 đã xác nhận datn_tests có 0 nguồn tồn tại sau rollback fixture. Khi tắt/gỡ Phase 4, giữ feature flag OFF và giữ index đã công bố để audit. Phase 5 cần xác nhận riêng.

Các dịch vụ datn-qa đã được dừng sau test, volume được giữ. Tra commit bằng `git log -1 -- docs/ai/test-evidence/phase-04.md`.
