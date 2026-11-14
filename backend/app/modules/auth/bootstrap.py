from pydantic import EmailStr, TypeAdapter
from sqlalchemy import text

from app.core.exceptions import DomainError
from app.core.security import hasher, validate_password
from app.modules.auth.service import audit


def bootstrap_admin(db, username: str, email: str, password: str):
    import re

    if not re.fullmatch(r"[A-Za-z0-9_.-]{3,100}", username):
        raise ValueError("Tên đăng nhập không hợp lệ")
    email = str(TypeAdapter(EmailStr).validate_python(email))
    validate_password(password)
    db.execute(text("SELECT pg_advisory_xact_lock(41770102)"))
    if db.scalar(
        text(
            "SELECT count(*) FROM user_roles ur JOIN roles r ON r.id=ur.role_id WHERE r.code='ADMIN'"
        )
    ):
        raise DomainError(
            409, "ADMIN_EXISTS", "Đã có quản trị viên; dùng quy trình mời/khôi phục tài khoản"
        )
    uid = db.scalar(
        text("""INSERT INTO users(username,email,password_hash,status,email_verified_at,password_changed_at)
        VALUES (:username,:email,:hash,'ACTIVE',now(),now()) RETURNING id"""),
        {"username": username, "email": email, "hash": hasher.hash(password)},
    )
    role = db.scalar(text("SELECT id FROM roles WHERE code='ADMIN'"))
    if role is None:
        raise DomainError(409, "BASELINE_REQUIRED", "Cần chạy migration và danh mục role trước")
    db.execute(
        text("INSERT INTO user_roles(user_id,role_id) VALUES (:uid,:role)"),
        {"uid": uid, "role": role},
    )
    db.execute(text("INSERT INTO user_settings(user_id) VALUES (:uid)"), {"uid": uid})
    audit(db, uid, "ADMIN_BOOTSTRAPPED")
    db.commit()
    return uid
