# Tiến độ triển khai DATN

## Trạng thái ngày 14/11/2026

Chưa hoàn chỉnh V1; chưa được nghiệm thu. Không có backend ở baseline.

| Phase | Trạng thái | Kết quả / phần còn lại |
|---|---|---|
| 0 — Kiểm kê | DONE (kiểm kê tĩnh) | 100 source, 50 trang, 89 API, 57 bảng; ma trận và SHA256 baseline; còn kiểm chứng từng use case trong phase triển khai |
| 1 — DB/lõi/Docker | IN_PROGRESS | Đang tạo baseline nguyên bản và lõi FastAPI; Docker daemon chưa sẵn |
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

Hoàn thiện baseline/lõi, dựng cluster PostgreSQL kiểm thử riêng, kiểm migration mới/adopt/drift và health/errors; commit hạ tầng sau test. Sau đó lát cắt auth thật → /me → frontend, không tạo user demo trong app DB.
