# Hệ thống Quản lý Thực tập và Đồ án tốt nghiệp

Frontend React/Vite/TypeScript hiện có được giữ nguyên thiết kế. Backend dùng FastAPI sync, SQLAlchemy 2, PostgreSQL, Alembic và MinIO. **Dự án đang triển khai, chưa nghiệm thu toàn bộ V1.** Trạng thái chính xác: [docs/progress.md](docs/progress.md).

## Chạy bằng Docker Compose

Cần Docker Desktop/Compose hoạt động. Trong PowerShell tại thư mục dự án:

```powershell
Copy-Item .env.docker.example .env.docker
# Điền POSTGRES_PASSWORD, JWT_SECRET (>=32 ký tự), MINIO_ROOT_USER/PASSWORD riêng.
# Không commit .env.docker; không ghi đè .env SMTP đang có.
docker compose --env-file .env.docker -f compose.yaml -f compose.dev.yaml --profile dev config --quiet
docker compose --env-file .env.docker -f compose.yaml -f compose.dev.yaml --profile dev up --build
```

- Web: http://localhost:3000; Swagger: http://localhost:8000/docs; Mailpit: http://localhost:8025.
- PostgreSQL dev: localhost:5433; MinIO dev: localhost:9000, console localhost:9001.
- Production: `docker compose --env-file .env.docker up --build -d`, reverse proxy HTTPS, WEB_ORIGIN đúng URL và COOKIE_SECURE=true.
- Compose chạy migrate và tạo bucket private trước API. Health live kiểm process, ready kiểm DB/revision/storage thực.
- Docker QA PostgreSQL17/MinIO/API/Nginx/Mailpit đã kiểm build/up/health/restart/persistence thực; backup/restore và nghiệm thu production còn thiếu. MinIO build từ source official ghim release vì image registry cũ không tải được.

## Database và tài khoản đầu tiên

Baseline gốc: `docs/nguon/DA.sql`, bản triển khai byte-identical: `backend/alembic/baseline/DA.sql`. Giữ đủ 57 bảng, extensions, triggers, constraints và seed 8 roles. Không seed user/điểm/hồ sơ demo.

```powershell
docker compose --env-file .env.docker exec api python scripts/check_schema.py
docker compose --env-file .env.docker exec api python scripts/bootstrap_admin.py
```

Bootstrap yêu cầu người vận hành xác minh danh tính/email, nhập password ẩn; chỉ chạy khi chưa có admin. Tài khoản khác được cấp qua lời mời có SMTP thực. DN không được đăng ký tự do. Có thể dùng Swagger để tạo danh mục và hồ sơ chính thức theo quyền TRAINING; không tạo giả hồ sơ từ một file chỉ có mã SV/tên/lớp.

Migrations: `python -m alembic upgrade head` trong backend. DB rỗng được tạo schema; DB đã import chỉ nhận baseline sau so khớp catalog, không import chồng hoặc stamp mù. Nếu lệch schema, lệnh dừng. Không chạy DROP/TRUNCATE/down -v. Named volumes bảo toàn PostgreSQL và MinIO khi restart.

## Chạy trên host và kiểm thử

```powershell
python -m venv backend/.venv
backend/.venv/Scripts/python.exe -m pip install -e 'backend[test]'
npm.cmd ci --prefix frontend
npm.cmd run lint --prefix frontend
npm.cmd run build --prefix frontend
npm.cmd test --prefix frontend
backend/.venv/Scripts/python.exe scripts/start_test_postgres.py
backend/.venv/Scripts/python.exe scripts/prepare_test_databases.py datn_tests datn_adopt
$env:TEST_DATABASE_URL='postgresql+psycopg://datn_test@127.0.0.1:55432/datn_tests'
cd backend
.venv/Scripts/python.exe -X utf8 -m pytest -q
.venv/Scripts/python.exe -m ruff check .
```

Cluster test riêng chỉ listen loopback:55432, khác DB host:5432; fixture rollback cả khi service commit. Không dùng cluster trust-auth này để chạy app thật. Backend host cần nạp DATABASE_URL/JWT_SECRET/STORAGE_* vào environment rồi chạy Uvicorn; frontend dùng `/api/v1` với Vite proxy, `API_PROXY_TARGET=http://localhost:8000`.

E2E cần Edge: `npm.cmd ci --prefix tests/e2e`, sau đó `backend/.venv/Scripts/python.exe -X utf8 scripts/run_auth_e2e.py` tại root. Script kiểm UI → HTTP → PostgreSQL thật và rollback toàn bộ fixture. OpenAPI export: `python scripts/export_openapi.py` trong backend.

## Phạm vi và tài liệu

Phân hệ kiểm tra tương đồng Word/PDF đang ở Phase 8 với dữ liệu tổng hợp trên QA. Trạng thái gate MVP, cách kiểm thử và vận hành nằm trong [bằng chứng nghiệm thu](docs/ai/test-evidence/phase-08.md) và [runbook AI](docs/ai/runbook.md).

- [Thiết kế kiểm tra tương đồng Word/PDF và tiến độ nghiệm thu từng phase](docs/ai/plagiarism-implementation-plan.md).

- [Vận hành, SMTP, bootstrap, backup/restore](docs/operations.md).
- [Màn hình](docs/architecture/frontend-screen-map.md), [contract](docs/architecture/api-contract-matrix.md), [schema mapping](docs/architecture/schema-mapping.md), [quyết định/gap](docs/architecture/gap-decisions.md).
- [Nghiệm thu](docs/testing/acceptance-matrix.md), [kết quả test thực tế](docs/testing/test-results.md).
- Patch riêng cho frontend gốc untracked ở `docs/changes/`; không apply lại lên source đã sửa. Không push tự động.

Browser Network phải thấy HTTP thật `/api/v1`, không mock adapter. Đối chiếu bản ghi PostgreSQL sau mutation; token không nằm trong localStorage/sessionStorage. Những module chưa triển khai hiện trả lỗi thật, không có dữ liệu fallback giả. Backup/restore và các phase còn thiếu chưa được nghiệm thu; xem progress trước khi vận hành dữ liệu thật.
