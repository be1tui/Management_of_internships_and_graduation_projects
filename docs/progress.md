# Tiến độ triển khai DATN

## Trạng thái ngày 14/11/2026

Chưa hoàn chỉnh V1; chưa được nghiệm thu. Không có backend ở baseline.

| Phase | Trạng thái | Kết quả / phần còn lại |
|---|---|---|
| 0 — Kiểm kê | DONE (kiểm kê tĩnh) | 100 source, 50 trang, 89 API, 57 bảng; ma trận và SHA256 baseline; còn kiểm chứng từng use case trong phase triển khai |
| 1 — DB/lõi/Docker | IN_PROGRESS | Baseline/lõi được kiểm thử PG18: 12 PASS; Compose config PASS; Docker build/runtime/PG17 còn BLOCKED |
| 2 — Auth/học vụ | TODO | JWT/session/refresh/RBAC, bootstrap, import và eligibility |
| 3 — File | TODO | Bytes/MinIO/scanner/download theo scope |
| 4 — DN/thực tập | TODO | Partnership, quota, placement, hồ sơ/điểm TT |
| 5 — Đồ án | TODO | Proposal/weekly/submission versions, phản biện |
| 6 — Hội đồng/điểm | TODO | Lịch đồng thời, rubric, khóa/công bố/phúc khảo |
| 7 — Hỗ trợ | TODO | Dashboard SQL, notification, audit, export |
| 8 — E2E | TODO | Cắt mock, nối toàn FE, Playwright/contract/persistence |

## Git và dữ liệu gốc

- Nhánh main chưa có commit khi bắt đầu; `.env.example`, `.gitignore`, README, 3 tài liệu hướng dẫn, docs/nguon và frontend là dữ liệu người dùng untracked.
- Không tự commit các file gốc. Chỉ stage file mới do phiên tạo. Không push.
- Không đọc/ghi giá trị SMTP nhạy cảm vào log, không commit `.env`. Không chạy DROP/TRUNCATE/down -v.
- Baseline: `docs/architecture/baseline-sha256.json`; generator: `python scripts/audit_repository.py` (chỉ chạy lại khi muốn cập nhật baseline, không ghi đè bằng source đã sửa).

## Kiểm thử đã chạy

- `npm.cmd run lint` tại frontend: PASS.
- `npm.cmd run build`: PASS, cảnh báo bundle >500kB.
- `npm.cmd test`: FAIL trước khi chạy testcase (`tsx`/uv_os_get_passwd ENOMEM trong môi trường restricted).
- `docker info`: BLOCKED, named pipe docker_engine không tồn tại.
- `pg_isready localhost:5432`: server host đang chạy; không kết nối sửa database này.

## Bước tiếp theo

Tiếp tục lát cắt auth thật → /me → frontend, bootstrap thủ công, không tạo user demo trong app DB. Sau đó học vụ/import/eligibility; tiếp tục Phase 3–8 theo ma trận.

## Lát cắt Phase 1 đã code và kiểm thử

- Baseline Alembic giữ nguyên 57 bảng/role-only seed, transactional advisory lock; adoption so khớp columns/types/defaults, constraints, indexes, triggers, functions, RLS/policies và extensions trước khi ghi revision. Downgrade phá dữ liệu bị chặn.
- SQLAlchemy mapping phản chiếu đầy đủ 57 bảng (lazy), Session/request; exception envelope, request ID/log không body/token, pagination giới hạn.
- Route đã hoạt động trong test: GET /health/live, GET /health/ready (503 chính xác khi storage chưa có), unknown route 404 chuẩn; chưa có API nghiệp vụ.
- Compose PostgreSQL17/MinIO/private initializer/migrate/API/web/Mailpit dev; Dockerfiles, Nginx SPA/proxy, requirements lock và npm lockfile. Frontend UI chưa thay.
- `pytest -q`: 12 PASS trên cluster test PG18 riêng 127.0.0.1:55432. Xác minh DB rỗng không sinh nghiệp vụ, repeat upgrade, adoption giữ sentinel, drift bị chặn, ORM đủ 57 bảng.
- `ruff check backend`: PASS. `docker compose config --quiet` cả production/dev: PASS. Docker runtime/PG17/storage/E2E/restore: NOT_RUN/BLOCKED daemon.
- Commit kiểm kê: `0125e21`. Xem `docs/operations.md` để chạy Windows/Docker và tiếp tục test.
