# Phase 1 — Đặc tả kỹ thuật trước khi code

**Ngày 25/11/2026 · PASS cho thiết kế trong phạm vi QA đã xác nhận.** Branch feat/ai-plagiarism-detection, base fbe886b083efea91db57249645eb698653a01699. Đặc tả v7.0 tại root có SHA-256 6B24F239ACE45812194476BC41E71F9D28CB8EB40B7770E9C7A1424116D677BD. Đã đọc lại đặc tả, evidence Phase 0 và source tại base trước khi thiết kế.

## 1. Phạm vi bàn giao và quyết định

| Chủ đề | Trạng thái |
|---|---|
| Dữ liệu | Người dùng xác nhận QA chỉ sử dụng tài liệu tự tạo. Tất cả nghiệp vụ AI liên quan dữ liệu thật ở OFF cho đến khi trường phê duyệt. |
| Quy tắc QA | Người dùng xác nhận 2 lượt nháp mỗi đồ án, hoàn lượt khi chưa có kết quả hữu dụng, GVPB chỉ đúng version đang được giao, batch tối đa 50, cooldown 5 phút, verify mặc định như cũ và override tắt. |
| Thiết kế | Hoàn thành [domain/RBAC](../domain-and-rbac.md), [schema/API](../database-and-api.md), [privacy/threat model](../privacy-and-threat-model.md), [algorithm/benchmark](../algorithm-and-benchmark.md). Kế hoạch và tài liệu chỉ mục liên kết tới hồ sơ mới. |
| Cấu hình kỹ thuật QA | Các budget, timeout/lease, tokenizer dự kiến, cohort tối thiểu, ngưỡng matcher và profile máy là quyết định thiết kế đề xuất của người soạn. Phải đo và khóa revision theo protocol; chưa có kết quả nghiệm thu các giá trị đó. |
| Policy thực tế | BLOCKED chờ người có thẩm quyền phê duyệt căn cứ xử lý, quyền nguồn/đoạn trích, retention/backup, tài liệu mật, đối soát và override, ngưỡng học vụ nếu có, egress/provider. |

## 2. Bằng chứng chạy trong Phase 1

Windows PowerShell, venv của backend và node_modules hiện có. Cùng project QA datn-qa đã kiểm ở [Phase 0](phase-00.md). Test SQL/file chạy qua TestClient với DB, MinIO, ClamAV thật; fixture tự tạo. Runner đọc cấu hình QA riêng; báo cáo chỉ ghi trạng thái và tên dịch vụ. Docker Desktop đã chạy sẵn, tám container QA ở trạng thái exited trước phiên. Tiền tố Compose dưới đây là `docker compose -p datn-qa --env-file tests/.runtime/qa.env -f compose.yaml -f compose.qa.yaml --profile dev`.

| Lệnh (root nếu không ghi khác) | Exit | Kết quả thực tế |
|---|---:|---|
| git status --short --branch và git rev-parse HEAD | 0 | Đúng branch/base, chỉ có thay đổi .gitignore chưa stage của người dùng. |
| docker desktop start --timeout 90 | 0 | Desktop báo already running. |
| Compose ps -a --format '{{.Service}} {{.State}} {{.Health}}' rồi start db minio clamav mailpit | 0 từng lệnh | Khởi động bốn container QA đã có. |
| `backend/.venv/Scripts/python.exe -c "import socket; s=socket.create_connection(('127.0.0.1',13310),5); s.settimeout(3); s.sendall(b'zVERSION\0'); print(s.recv(256))"` | 0 | clamd trả 1.5.4/28193, chữ ký ngày 24/11/2026. |
| `backend/.venv/Scripts/python.exe -X utf8 scripts/run_qa_tests.py tests/test_files.py tests/test_thesis_submissions_review.py tests/test_thesis_weekly.py tests/test_thesis_proposals.py tests/test_foundation.py --tb=line -p no:cacheprovider` | 0 | **32 passed**, 0 failed/skip, 1 StarletteDeprecationWarning, 16,60 giây. Có đối chiếu schema, verify, nộp lại, ACL và file/scanner. |
| `.\.venv\Scripts\python.exe -m ruff check --no-cache app tests` tại backend | 0 | PASS. |
| `npm.cmd run lint` và `npm.cmd run build` tại frontend | 0 từng lệnh | TypeScript PASS. Vite 8.3.8 build 2.396 module, cảnh báo chunk >500 kB như baseline. |
| `npm.cmd test` tại frontend | 0 | **8 passed**, 0 fail/skip. |
| Compose stop db minio clamav mailpit | 0 | Dừng bốn service đã khởi động, giữ volume và trạng thái Docker Desktop ban đầu. |
| Kiểm tra tĩnh tài liệu bằng Python tại root theo đoạn bên dưới | 0 | 19 route của master có trong contract, 8 role có hàng riêng trong ma trận, 7 tham chiếu dạng public.table.column trong thiết kế tồn tại trong DDL. Phép kiểm này xét tên; semantics transaction, DTO và trigger được đối chiếu riêng bằng đọc source. |

Tái hiện kiểm tên trong PowerShell bằng cách đưa đoạn Python sau qua stdin cho `python -`:
```python
from pathlib import Path
import re
spec = next(Path('.').glob('MASTER_PROMPT_CODEX*.md')).read_text(encoding='utf8')
api = Path('docs/ai/database-and-api.md').read_text(encoding='utf8')
rbac = Path('docs/ai/domain-and-rbac.md').read_text(encoding='utf8')
ddl = Path('backend/alembic/baseline/DA.sql').read_text(encoding='utf8')
routes = re.findall(r'^\| (GET|POST|DELETE|PATCH) `([^\s`]+)` \|', spec, re.M)
assert routes and all('| '+m+' '+p+' |' in api for m,p in routes)
roles = set(re.findall(r'^\| (STUDENT|ADVISOR|REVIEWER|FACULTY|PANEL|TRAINING|ADMIN|ENTERPRISE) \|', rbac, re.M))
assert len(roles) == 8
refs = set(re.findall(r'public\.(\w+)\.(\w+)', api))
for table,col in refs:
    body = re.search(r'CREATE TABLE '+table+r' \((.*?)\n\);', ddl, re.S)
    assert body and re.search(r'^\s*'+col+r'\s+', body[1], re.M), (table,col)
print('routes', len(routes), 'roles', len(roles), 'public_columns', len(refs))
```

## 3. Nghiệm thu, rủi ro và Git

* PASS cho gate thiết kế QA: có state machine/ERD, contract, tám role, privacy/retention, threat model, protocol benchmark và xác nhận quy tắc QA. Schema ai, worker, các route mới và parser chưa được triển khai. Migration/API runtime không thay đổi.
* P1: quyền đọc bài/file học vụ cũ rộng hơn version GVPB. Predicate mới phải kiểm cả version, role còn hạn và trạng thái phân công mỗi lần đọc. defense_schedules chỉ gắn assignment_id; khi thiếu binding phiên/version, PANEL không được xem. Verify có nguy cơ dùng stale report; kiểm snapshot/version trong transaction khi thử gate ON. Kiểm chứng bằng test âm và concurrency ở Phase 5–7.
* P2: cần đo ngân sách CPU/RAM và recall của tokenizer/retrieval. Đổi tham số sau khi xem held-out làm mất tính độc lập; phải dùng tập mới. Với DOCX có tracked changes/footnote và PDF thiếu text, lưu warning/coverage theo thiết kế.
* NOT RUN: kiểm thử tính năng AI, full regression, browser E2E, backup/restore, UAT, benchmark; chưa có dataset revision/corpus/p50/p95/max/peak RAM hay metric AI. Regression trong bảng chỉ chứng minh baseline đã chạy lại.
* Chỉ stage tài liệu Phase 1 và các liên kết chỉ mục; không stage .gitignore, không sửa source, không push. Tra commit chứa bằng chứng bằng `git log -1 -- docs/ai/test-evidence/phase-01.md`. Hash và trạng thái sau commit có trong báo cáo bàn giao.
* Dừng sau Phase 1. Phase 2 chỉ bắt đầu khi người dùng xác nhận triển khai parser PDF/DOCX, normalization, coverage và offsets với fixture tự tạo.
