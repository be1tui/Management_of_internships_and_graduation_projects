import json
import logging
from datetime import timedelta
from urllib.parse import urlencode
from uuid import UUID, uuid4

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import DomainError
from app.core.mail import send_action_email
from app.core.permissions import Principal, lock_actor
from app.core.security import (
    create_access_token,
    digest_token,
    hasher,
    new_secret,
    now,
    verify_password,
)
from app.modules.auth import repository as repo

logger = logging.getLogger("datn.auth")


def audit(db, actor, action, entity_id=None, entity="users"):
    db.execute(
        text(
            "INSERT INTO audit_logs(actor_id,entity,entity_id,action) VALUES (:uid,:entity,:id,:action)"
        ),
        {"uid": actor, "id": entity_id or actor, "action": action, "entity": entity},
    )


def revoke_all(db, uid, reason):
    db.execute(
        text(
            "UPDATE auth_sessions SET revoked_at=now(),revoke_reason=:reason WHERE user_id=:uid AND revoked_at IS NULL"
        ),
        {"uid": uid, "reason": reason},
    )


def issue_session(db, user, ip, agent, family=None, expires_at=None):
    token = new_secret()
    sid = uuid4()
    expiry = expires_at or now() + timedelta(days=get_settings().refresh_token_days)
    db.execute(
        text("""INSERT INTO auth_sessions(id,user_id,refresh_token_hash,family_id,expires_at,last_seen_at,ip_address,user_agent)
        VALUES (:id,:uid,:hash,:family,:expires,now(),CAST(:ip AS inet),:agent)"""),
        {
            "id": sid,
            "uid": user["id"],
            "hash": digest_token(token),
            "family": family or uuid4(),
            "expires": expiry,
            "ip": ip,
            "agent": (agent or "")[:1000],
        },
    )
    access = create_access_token(user["id"], sid, user["authz_version"])
    return (
        {
            "access_token": access,
            "token_type": "bearer",
            "expires_in": get_settings().access_token_minutes * 60,
        },
        token,
        expiry,
    )


def login(db: Session, identifier: str, password: str, ip: str, agent: str):
    # Serialize attempts for a given address, including nonexistent identifiers.
    db.execute(
        text("SELECT pg_advisory_xact_lock(hashtextextended(:key,0))"), {"key": "datn-login:" + ip}
    )
    attempts = db.scalar(
        text("""SELECT count(*) FROM audit_logs WHERE action='LOGIN_FAILED'
        AND ip=CAST(:ip AS inet) AND created_at>now()-interval '15 minutes'"""),
        {"ip": ip},
    )
    if attempts >= 30:
        raise DomainError(429, "RATE_LIMITED", "Vui lòng thử lại sau")
    user = (
        db.execute(
            text(
                "SELECT * FROM users WHERE username=:identifier OR email=:identifier ORDER BY id LIMIT 1 FOR UPDATE"
            ),
            {"identifier": identifier.strip()},
        )
        .mappings()
        .first()
    )
    password_valid = verify_password(user["password_hash"] if user else None, password)
    valid = (
        user
        and user["status"] == "ACTIVE"
        and password_valid
        and (user["locked_until"] is None or user["locked_until"] <= now())
    )
    if not valid:
        if (
            user
            and user["status"] == "ACTIVE"
            and (user["locked_until"] is None or user["locked_until"] <= now())
        ):
            db.execute(
                text("""UPDATE users SET failed_login_count=CASE WHEN locked_until IS NOT NULL THEN 1 ELSE failed_login_count+1 END,
                locked_until=CASE WHEN (CASE WHEN locked_until IS NOT NULL THEN 1 ELSE failed_login_count+1 END)>=5
                  THEN now()+interval '15 minutes' ELSE NULL END WHERE id=:uid"""),
                {"uid": user["id"]},
            )
        db.execute(
            text(
                "INSERT INTO audit_logs(actor_id,entity,entity_id,action,ip) VALUES (:uid,'users',:uid,'LOGIN_FAILED',CAST(:ip AS inet))"
            ),
            {"uid": user["id"] if user else None, "ip": ip},
        )
        # Failed-attempt counters must persist even though the response is 401.
        db.commit()
        raise DomainError(401, "INVALID_CREDENTIALS", "Thông tin đăng nhập không hợp lệ")
    db.execute(
        text(
            "UPDATE users SET failed_login_count=0,locked_until=NULL,last_login_at=now() WHERE id=:uid"
        ),
        {"uid": user["id"]},
    )
    db.execute(
        text("INSERT INTO user_settings(user_id) VALUES (:uid) ON CONFLICT (user_id) DO NOTHING"),
        {"uid": user["id"]},
    )
    result = issue_session(db, user, ip, agent)
    audit(db, user["id"], "LOGIN")
    db.commit()
    return result


def refresh(db: Session, token: str | None, ip: str, agent: str):
    if not token or len(token) > 200:
        raise DomainError(401, "INVALID_REFRESH", "Phiên đăng nhập không hợp lệ")
    hashed = digest_token(token)
    uid = db.scalar(
        text("SELECT user_id FROM auth_sessions WHERE refresh_token_hash=:hash"), {"hash": hashed}
    )
    if uid is None:
        raise DomainError(401, "INVALID_REFRESH", "Phiên đăng nhập không hợp lệ")
    # Fixed lock order: user, then session. Old hashes remain as reuse detectors.
    user = (
        db.execute(text("SELECT * FROM users WHERE id=:uid FOR UPDATE"), {"uid": uid})
        .mappings()
        .one()
    )
    session = (
        db.execute(
            text("SELECT * FROM auth_sessions WHERE refresh_token_hash=:hash FOR UPDATE"),
            {"hash": hashed},
        )
        .mappings()
        .one()
    )
    if session["revoked_at"] is not None:
        if session["revoke_reason"] == "ROTATED":
            db.execute(
                text(
                    "UPDATE auth_sessions SET revoked_at=COALESCE(revoked_at,now()),revoke_reason='REFRESH_REUSE' WHERE family_id=:family"
                ),
                {"family": session["family_id"]},
            )
            audit(db, uid, "REFRESH_REUSE")
            db.commit()
        raise DomainError(401, "REFRESH_REUSED", "Phiên đăng nhập đã bị thu hồi")
    if user["status"] != "ACTIVE" or session["expires_at"] <= now():
        raise DomainError(401, "INVALID_REFRESH", "Phiên đăng nhập đã hết hạn")
    db.execute(
        text("UPDATE auth_sessions SET revoked_at=now(),revoke_reason='ROTATED' WHERE id=:id"),
        {"id": session["id"]},
    )
    result = issue_session(db, user, ip, agent, session["family_id"], session["expires_at"])
    db.commit()
    return result


def logout(db, principal: Principal, all_sessions=False):
    lock_actor(db, principal)
    if all_sessions:
        revoke_all(db, principal.user_id, "LOGOUT_ALL")
    else:
        db.execute(
            text("UPDATE auth_sessions SET revoked_at=now(),revoke_reason='LOGOUT' WHERE id=:sid"),
            {"sid": principal.session_id},
        )
    audit(db, principal.user_id, "LOGOUT_ALL" if all_sessions else "LOGOUT")
    db.commit()


def update_profile(db, principal, payload):
    lock_actor(db, principal)
    values = payload.model_dump(exclude_unset=True)
    if "skills" in values:
        student = db.scalar(
            text("SELECT user_id FROM student_profiles WHERE user_id=:uid"),
            {"uid": principal.user_id},
        )
        skills = values.pop("skills")
        if not student and skills:
            raise DomainError(403, "FIELD_NOT_EDITABLE", "Chỉ sinh viên được cập nhật kỹ năng")
        if student:
            db.execute(
                text("UPDATE student_profiles SET skills=:skills WHERE user_id=:uid"),
                {"skills": skills, "uid": principal.user_id},
            )
    if values:
        # Keys come only from extra=forbid Pydantic whitelist, never raw JSON input.
        assignments = ",".join(f"{field}=:{field}" for field in values)
        values = {key: (None if val == "" else val) for key, val in values.items()}
        db.execute(
            text(f"UPDATE users SET {assignments} WHERE id=:uid"),
            {**values, "uid": principal.user_id},
        )
    audit(db, principal.user_id, "PROFILE_UPDATED")
    db.commit()
    return repo.me_read(db, principal.user_id)


def update_settings(db, principal, payload):
    lock_actor(db, principal)
    values = payload.model_dump(exclude_unset=True)
    if values:
        assignments = ",".join(f"{field}=:{field}" for field in values)
        db.execute(
            text(f"UPDATE user_settings SET {assignments} WHERE user_id=:uid"),
            {**values, "uid": principal.user_id},
        )
    audit(db, principal.user_id, "SETTINGS_UPDATED")
    db.commit()
    return repo.settings_read(db, principal.user_id)


def change_password(db, principal, payload):
    user = lock_actor(db, principal)
    if not verify_password(user["password_hash"], payload.current_password):
        raise DomainError(400, "INVALID_PASSWORD", "Mật khẩu hiện tại không chính xác")
    if verify_password(user["password_hash"], payload.new_password):
        raise DomainError(422, "PASSWORD_UNCHANGED", "Mật khẩu mới phải khác mật khẩu hiện tại")
    db.execute(
        text(
            "UPDATE users SET password_hash=:hash,password_changed_at=now(),authz_version=authz_version+1 WHERE id=:uid"
        ),
        {"hash": hasher.hash(payload.new_password), "uid": principal.user_id},
    )
    revoke_all(db, principal.user_id, "PASSWORD_CHANGED")
    invalidate_action_tokens(db, principal.user_id)
    audit(db, principal.user_id, "PASSWORD_CHANGED")
    db.commit()


def list_sessions(db, principal):
    return [
        dict(row)
        for row in db.execute(
            text("""SELECT id,user_id,created_at,expires_at,last_seen_at,revoked_at,
        ip_address::text ip_address,user_agent,(id=:sid) is_current FROM auth_sessions
        WHERE user_id=:uid AND revoked_at IS NULL AND expires_at>now() ORDER BY created_at DESC"""),
            {"uid": principal.user_id, "sid": principal.session_id},
        ).mappings()
    ]


def revoke_session(db, principal, sid: UUID):
    lock_actor(db, principal)
    found = db.scalar(
        text(
            "UPDATE auth_sessions SET revoked_at=COALESCE(revoked_at,now()),revoke_reason='USER_REVOKED' WHERE id=:sid AND user_id=:uid RETURNING id"
        ),
        {"sid": sid, "uid": principal.user_id},
    )
    if not found:
        raise DomainError(404, "NOT_FOUND", "Không tìm thấy phiên đăng nhập")
    audit(db, principal.user_id, "SESSION_REVOKED")
    db.commit()


def invalidate_action_tokens(db, uid, purpose=None):
    db.execute(
        text(
            "UPDATE auth_action_tokens SET used_at=now() WHERE user_id=:uid AND used_at IS NULL AND (CAST(:purpose AS varchar) IS NULL OR purpose=:purpose)"
        ),
        {"uid": uid, "purpose": purpose},
    )


def action_token(db, uid, purpose, minutes=20):
    invalidate_action_tokens(db, uid, purpose)
    raw = new_secret()
    db.execute(
        text(
            "INSERT INTO auth_action_tokens(user_id,token_hash,purpose,expires_at) VALUES (:uid,:hash,:purpose,:expires)"
        ),
        {
            "uid": uid,
            "hash": digest_token(raw),
            "purpose": purpose,
            "expires": now() + timedelta(minutes=minutes),
        },
    )
    return raw


def forgot_password(db, identifier, ip):
    # Generic conditional response, including SMTP failure; never claim successful delivery.
    db.execute(
        text("SELECT pg_advisory_xact_lock(hashtextextended(:key,0))"), {"key": "datn-reset:" + ip}
    )
    count = db.scalar(
        text(
            "SELECT count(*) FROM audit_logs WHERE action='RESET_REQUESTED' AND ip=CAST(:ip AS inet) AND created_at>now()-interval '20 minutes'"
        ),
        {"ip": ip},
    )
    if count >= 5:
        raise DomainError(429, "RATE_LIMITED", "Vui lòng thử lại sau")
    user = (
        db.execute(
            text(
                "SELECT * FROM users WHERE username=:name OR email=:name ORDER BY id LIMIT 1 FOR UPDATE"
            ),
            {"name": identifier.strip()},
        )
        .mappings()
        .first()
    )
    db.execute(
        text(
            "INSERT INTO audit_logs(entity,action,ip) VALUES ('users','RESET_REQUESTED',CAST(:ip AS inet))"
        ),
        {"ip": ip},
    )
    if user and user["status"] == "ACTIVE" and user["email_verified_at"] is not None:
        token = action_token(db, user["id"], "RESET_PASSWORD", minutes=1)
        link = get_settings().web_origin + "/reset-password?" + urlencode({"token": token})
        try:
            send_action_email(user["email"], "Đặt lại mật khẩu DATN", link)
        except DomainError:
            invalidate_action_tokens(db, user["id"], "RESET_PASSWORD")
            audit(db, user["id"], "RESET_EMAIL_FAILED")
            logger.warning("action_email_delivery_failed")
    db.commit()


def consume_password_token(db, token, password, purpose):
    hashed = digest_token(token)
    uid = db.scalar(
        text("SELECT user_id FROM auth_action_tokens WHERE token_hash=:hash"), {"hash": hashed}
    )
    invalid = DomainError(400, "INVALID_ACTION_TOKEN", "Liên kết không hợp lệ hoặc đã hết hạn")
    if uid is None:
        raise invalid
    user = (
        db.execute(text("SELECT * FROM users WHERE id=:uid FOR UPDATE"), {"uid": uid})
        .mappings()
        .one()
    )
    action = (
        db.execute(
            text("SELECT * FROM auth_action_tokens WHERE token_hash=:hash FOR UPDATE"),
            {"hash": hashed},
        )
        .mappings()
        .one()
    )
    required_status = "INVITED" if purpose == "ACCOUNT_INVITE" else "ACTIVE"
    if (
        action["purpose"] != purpose
        or action["used_at"] is not None
        or action["expires_at"] <= now()
        or user["status"] != required_status
    ):
        raise invalid
    db.execute(
        text(
            "UPDATE users SET password_hash=:hash,status='ACTIVE',password_changed_at=now(),email_verified_at=COALESCE(email_verified_at,now()),failed_login_count=0,locked_until=NULL,authz_version=authz_version+1 WHERE id=:uid"
        ),
        {"hash": hasher.hash(password), "uid": uid},
    )
    db.execute(
        text("INSERT INTO user_settings(user_id) VALUES (:uid) ON CONFLICT (user_id) DO NOTHING"),
        {"uid": uid},
    )
    if purpose == "ACCOUNT_INVITE":
        db.execute(
            text("UPDATE enterprise_members SET active=true WHERE user_id=:uid AND active=false"),
            {"uid": uid},
        )
    invalidate_action_tokens(db, uid)
    revoke_all(db, uid, purpose)
    audit(db, uid, purpose)
    db.commit()


def request_email_change(db, principal, new_email):
    user = lock_actor(db, principal)
    email = str(new_email)
    if db.scalar(text("SELECT id FROM users WHERE email=:email"), {"email": email}):
        raise DomainError(409, "EMAIL_UNAVAILABLE", "Không thể sử dụng email này")
    token = action_token(db, user["id"], "CHANGE_EMAIL", minutes=1)
    db.execute(
        text(
            "UPDATE auth_action_tokens SET metadata_json=CAST(:metadata AS jsonb) WHERE token_hash=:hash"
        ),
        {"metadata": json.dumps({"new_email": email}), "hash": digest_token(token)},
    )
    link = (
        get_settings().web_origin
        + "/account/activate?"
        + urlencode({"mode": "change-email", "token": token})
    )
    send_action_email(email, "Xác minh email mới DATN", link)
    # Alert the old mailbox without including the new address or a verification token.
    send_action_email(
        user["email"],
        "Cảnh báo: yêu cầu đổi email DATN",
        get_settings().web_origin + "/me/security",
    )
    audit(db, user["id"], "EMAIL_CHANGE_REQUESTED")
    db.commit()


def confirm_email_change(db, token):
    hashed = digest_token(token)
    uid = db.scalar(
        text("SELECT user_id FROM auth_action_tokens WHERE token_hash=:hash"), {"hash": hashed}
    )
    invalid = DomainError(400, "INVALID_ACTION_TOKEN", "Liên kết không hợp lệ hoặc đã hết hạn")
    if uid is None:
        raise invalid
    user = (
        db.execute(text("SELECT * FROM users WHERE id=:uid FOR UPDATE"), {"uid": uid})
        .mappings()
        .one()
    )
    action = (
        db.execute(
            text("SELECT * FROM auth_action_tokens WHERE token_hash=:hash FOR UPDATE"),
            {"hash": hashed},
        )
        .mappings()
        .one()
    )
    if (
        action["purpose"] != "CHANGE_EMAIL"
        or action["used_at"] is not None
        or action["expires_at"] <= now()
        or user["status"] != "ACTIVE"
    ):
        raise invalid
    email = action["metadata_json"].get("new_email")
    if not email:
        raise invalid
    db.execute(
        text(
            "UPDATE users SET email=:email,email_verified_at=now(),authz_version=authz_version+1 WHERE id=:uid"
        ),
        {"email": email, "uid": uid},
    )
    invalidate_action_tokens(db, uid)
    revoke_all(db, uid, "EMAIL_CHANGED")
    audit(db, uid, "EMAIL_CHANGED")
    db.commit()
