"""Manual, interactive bootstrap; no credential argument, env password or demo account."""

import getpass

from sqlalchemy.orm import Session

from app.db.session import get_engine
from app.modules.auth.bootstrap import bootstrap_admin

if __name__ == "__main__":
    print(
        "Chỉ dùng cho admin đầu tiên. Người vận hành phải xác minh danh tính/email ngoài hệ thống."
    )
    username = input("Tên đăng nhập: ").strip()
    email = input("Email đã được xác minh: ").strip()
    password = getpass.getpass("Mật khẩu (nhập ẩn): ")
    if password != getpass.getpass("Nhập lại mật khẩu: "):
        raise SystemExit("Mật khẩu không khớp; chưa tạo tài khoản")
    with Session(get_engine()) as db:
        uid = bootstrap_admin(db, username, email, password)
    print(f"Đã tạo admin {uid}; không có tài khoản mẫu khác.")
