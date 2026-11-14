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
