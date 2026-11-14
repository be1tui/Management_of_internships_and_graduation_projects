# Chạy và kiểm chứng hệ thống

Backend đang triển khai theo phase; xem progress trước khi sử dụng. Không có dữ liệu demo hoặc tài khoản mặc định.

## Docker (cần Docker Desktop/daemon hoạt động)

1. Sao chép `.env.docker.example` thành `.env.docker`; nhập secret riêng cho PostgreSQL, JWT (ít nhất 32 ký tự), MinIO. Không thay `.env` SMTP đang có.
2. Dev: `docker compose --env-file .env.docker -f compose.yaml -f compose.dev.yaml --profile dev up --build`.
3. Production: `docker compose --env-file .env.docker up --build -d`; đặt reverse proxy HTTPS ngoài web, WEB_ORIGIN đúng origin HTTPS và COOKIE_SECURE=true.
4. Web localhost:3000; API localhost:8000/docs trong dev; Mailpit localhost:8025. DB dev localhost:5433 (khác PostgreSQL host 5432).
5. `docker compose --env-file .env.docker logs migrate api` để kiểm migration/health; `/health/live` chỉ liveness; `/health/ready` phải kiểm DB, revision và bucket thật.

DB volume và MinIO volume bền vững. Không dùng `down -v`, DROP, TRUNCATE hoặc import lại DA.sql trên DB có bảng. Compose không mount DA.sql vào entrypoint PostgreSQL.

MinIO hiện dùng credential riêng của deployment nhưng cùng root key giữa initializer/API; cần cấp service account chỉ quyền bucket trước production. Bucket có anonymous policy sẽ làm initializer dừng, không tự đổi permission hoặc xóa object.

## Migration

- DB rỗng: `python -m alembic upgrade head` trong backend, dùng DATABASE_URL và các biến backend bắt buộc.
- DB đã import DA.sql: cùng lệnh trên, migration so sánh catalog với manifest trước khi ghi revision; giữ dữ liệu và không chạy lại DDL. Mismatch bất kỳ cột/constraint/index/trigger/function sẽ dừng.
- DB đã ở head: lệnh upgrade vẫn kiểm schema drift. `python scripts/check_schema.py` kiểm read-only bổ sung.
- Không có downgrade phá dữ liệu. Manifest tạo từ PostgreSQL 18 riêng trên host; khả năng tương thích catalog với PostgreSQL 17 Docker vẫn cần test thực tế.
- `backend/alembic/baseline/DA.sql` là bản sao byte-identical của nguồn chuẩn. Không sửa bản nguồn hoặc bỏ constraint để qua test.

## Backend trên host Windows

```powershell
python -m venv backend/.venv
backend/.venv/Scripts/python.exe -m pip install -e 'backend[test]'
# Nạp DATABASE_URL, JWT_SECRET, STORAGE_* vào environment bằng cơ chế quản lý secret.
cd backend
.venv/Scripts/python.exe -m alembic upgrade head
.venv/Scripts/python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --no-access-log
```

Session SQLAlchemy per request; service commit mutation, dependency rollback khi exception/đóng session. Models reflect đúng 57 bảng lazily, không có create_all hoặc seed từ source frontend. Read DTO phải whitelist, không serialize password_hash/refresh hash.

## Kiểm thử cô lập

```powershell
backend/.venv/Scripts/python.exe scripts/start_test_postgres.py
backend/.venv/Scripts/python.exe scripts/prepare_test_databases.py datn_tests datn_adopt
$env:TEST_DATABASE_URL='postgresql+psycopg://datn_test@127.0.0.1:55432/datn_tests'
cd backend
.venv/Scripts/python.exe -X utf8 -m pytest -q
.venv/Scripts/python.exe -m ruff check .
.venv/Scripts/python.exe scripts/export_openapi.py
```

Cluster test chỉ listen loopback:55432, trust auth chỉ dành test. Không dùng test cluster này cho app/deploy. Fixture rollback cả transaction ngoài, kể cả khi service commit; test adoption rollback cả DDL và sentinel. Không có cleanup bằng DROP. Dừng bằng pg_ctl theo đường dẫn in bởi script, không xóa data.

Frontend: `npm.cmd ci`, `npm.cmd run lint`, `npm.cmd run build`, `npm.cmd test`. Browser Network phải thấy request /api/v1 thật, không có mock adapter.

## Backup/restore

Chưa có job backup và chưa nghiệm thu restore. Không hiển thị trạng thái backup thành công. Khi vận hành: bảo trì ngừng ghi, pg_dump custom-format bằng công cụ PostgreSQL đúng phiên bản và sao chép MinIO objects/metadata nhất quán; mã hóa, giới hạn truy cập, kiểm checksum. Phục hồi vào DB/bucket mới, kiểm `check_schema.py`, đếm bản ghi, file checksum và workflow trước khi đổi traffic. Không restore đè DB đang có dữ liệu. Tự động hóa và diễn tập restore còn TODO.
