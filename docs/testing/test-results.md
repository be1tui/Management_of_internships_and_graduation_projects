# Kết quả kiểm thử thực tế

Ngày 14/11/2026; Windows, Python 3.12.10, Node 24.22.1.

| Lệnh | Kết quả | Phạm vi |
|---|---|---|
| python scripts/audit_repository.py | PASS | Assert 50 trang, 89 API, 57 bảng; đọc 100 source |
| npm.cmd run lint (frontend) | PASS | TypeScript baseline |
| npm.cmd run build (frontend) | PASS | Vite baseline, warning bundle >500kB |
| npm.cmd test (frontend) | FAIL môi trường | tsx uv_os_get_passwd ENOMEM; chưa chạy testcase |
| docker info | BLOCKED | docker_engine pipe không có; không được coi Compose runtime PASS |
| pip install backend[test] trong sandbox | FAIL môi trường | Network WinError10013; đã yêu cầu escalation tải dependencies |

Chưa chạy migration/API/E2E ở thời điểm commit kiểm kê. Xem các cập nhật tiếp theo bên dưới.

## Phase 1 — baseline và lõi

- `pip install -e backend[test]`: PASS sau escalation mạng. Binding Argon2 26.2 bị Windows Application Control chặn; pin 21.2.0 và chạy lại thành công.
- Cluster PostgreSQL18 riêng user datn_test, loopback:55432; không kết nối sửa DB thật :5432.
- `TEST_DATABASE_URL=.../datn_tests; .venv/Scripts/python.exe -X utf8 -m pytest -q`: **12 passed** (1.48s). Một warning deprecation Starlette/httpx.
- Các ca: liveness/404/request ID, validation config/page, fresh baseline đủ 57 bảng/8 role/không nghiệp vụ, SQL source identical, ORM 57 models, drift cột/trigger/default, repeat migration, adoption giữ dữ liệu rồi rollback, readiness không xanh giả khi storage thiếu.
- `ruff check backend`: PASS; `docker compose -f compose.yaml config --quiet` và compose dev: PASS (credential tổng hợp chỉ để parse config, không dùng runtime).
- Docker build/start/restart/PG17/MinIO/upload/SMTP/Playwright/backup restore: **NOT_RUN**, daemon không có. Không suy ra runtime PASS từ compose config.
