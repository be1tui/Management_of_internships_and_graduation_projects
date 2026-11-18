"""Partnership service: tạo, duyệt và mời thành viên doanh nghiệp PARTNER.

Chỉ TRAINING (toàn trường hoặc đúng khoa) thực hiện.
Không tạo tài khoản DN ngoài quy trình invite.
Không ADMIN bypass.
"""

import json
from datetime import date
from urllib.parse import urlencode
from uuid import uuid4

from sqlalchemy import text

from app.core.exceptions import DomainError
from app.core.mail import send_action_email
from app.core.permissions import lock_actor
from app.core.security import digest_token
from app.modules.academic.catalog_changes import with_revision
from app.modules.admin.service import search_pattern
from app.modules.auth.service import action_token

# ---------------------------------------------------------------------------
# Shared helpers
# ---------------------------------------------------------------------------


def _require_training(principal):
    """Cần TRAINING (Phòng Đào tạo) để lập hồ sơ đối tác và cấp tài khoản DN."""
    if not principal.has_role("TRAINING"):
        raise DomainError(
            403,
            "FORBIDDEN",
            "Cần vai trò Phòng Đào tạo để lập hồ sơ đối tác hoặc cấp tài khoản doanh nghiệp",
        )


def _require_faculty(principal):
    """Cần FACULTY (Quản lý Khoa) để duyệt và kích hoạt đối tác liên kết."""
    if not principal.has_role("FACULTY"):
        raise DomainError(
            403,
            "FORBIDDEN",
            "Cần vai trò Quản lý Khoa để duyệt và kích hoạt đối tác liên kết",
        )


def _notify_role_users(
    db,
    role_code: str,
    notif_type: str,
    subject: str,
    payload: dict,
    extra_recipient_id=None,
):
    recipient_ids = set(
        db.scalars(
            text(
                """SELECT DISTINCT ur.user_id
                   FROM user_roles ur
                   JOIN roles r ON r.id = ur.role_id
                   JOIN users u ON u.id = ur.user_id
                   WHERE r.code = :code
                     AND u.status = 'ACTIVE'
                     AND (ur.valid_from IS NULL OR ur.valid_from <= now())
                     AND (ur.valid_to IS NULL OR ur.valid_to > now())"""
            ),
            {"code": role_code},
        ).all()
    )
    if extra_recipient_id:
        recipient_ids.add(extra_recipient_id)
    payload_json = json.dumps(payload, default=str)
    for rid in recipient_ids:
        db.execute(
            text(
                """INSERT INTO notifications(recipient_id, type, subject, payload_json)
                   VALUES(:rid, :type, :subject, CAST(:payload AS jsonb))"""
            ),
            {"rid": rid, "type": notif_type, "subject": subject, "payload": payload_json},
        )


SELECT_PARTNERSHIP = """
SELECT ep.*,
    e.legal_name enterprise_name,
    e.tax_code enterprise_tax_code, e.tax_code tax_code,
    e.address enterprise_address, e.address address,
    e.website enterprise_website, e.website website,
    e.email contact_email, e.phone contact_phone, e.contact_person,
    e.status enterprise_status,
    u.username verified_by_username
FROM enterprise_partnerships ep
JOIN enterprises e ON e.id = ep.enterprise_id
LEFT JOIN users u ON u.id = ep.verified_by
"""


def _row_to_dict(row):
    return with_revision("enterprise_partnerships", dict(row))


def _get_partnership(db, partnership_id, lock=False):
    suffix = " FOR UPDATE OF ep" if lock else ""
    row = (
        db.execute(
            text(SELECT_PARTNERSHIP + " WHERE ep.id=:id" + suffix),
            {"id": partnership_id},
        )
        .mappings()
        .first()
    )
    if not row:
        raise DomainError(404, "NOT_FOUND", "Không tìm thấy liên kết doanh nghiệp")
    return dict(row)


def _audit(db, principal, partnership_id, action, before, after, reason=None):
    params = {
        "actor": principal.user_id,
        "id": partnership_id,
        "action": action,
        "before": json.dumps(before, default=str) if before else None,
        "after": json.dumps(after, default=str),
        "reason": reason,
    }
    db.execute(
        text(
            """INSERT INTO audit_logs(actor_id,entity,entity_id,action,before_json,after_json)
            VALUES(:actor,'enterprise_partnerships',:id,:action,
                   CAST(:before AS jsonb),CAST(:after AS jsonb))"""
        ),
        params,
    )
    if reason:
        db.execute(
            text(
                """INSERT INTO approval_events(entity_type,entity_id,action,actor_id,reason,before_json,after_json)
                VALUES('enterprise_partnerships',:id,:action,:actor,:reason,
                       CAST(:before AS jsonb),CAST(:after AS jsonb))"""
            ),
            params,
        )


# ---------------------------------------------------------------------------
# List
# ---------------------------------------------------------------------------


def list_partnerships(db, principal, page, search=None, status=None):
    cond = "(CAST(:search AS text) IS NULL OR e.legal_name ILIKE :pattern OR e.tax_code ILIKE :pattern OR ep.reference_no ILIKE :pattern)"
    if status:
        cond += " AND ep.status=:status"
    params = {
        "search": (search or "").strip() or None,
        "pattern": search_pattern(search),
        "status": status,
        "offset": page.offset,
        "limit": page.page_size,
    }
    if principal.has_role("TRAINING") or principal.has_role("FACULTY"):
        pass
    elif principal.has_role("ENTERPRISE"):
        cond += " AND EXISTS (SELECT 1 FROM enterprise_members em WHERE em.enterprise_id = ep.enterprise_id AND em.user_id = :actor_uid AND em.active = true)"
        params["actor_uid"] = principal.user_id
    else:
        raise DomainError(403, "FORBIDDEN", "Không có quyền xem liên kết doanh nghiệp")
    total = db.scalar(
        text(
            "SELECT count(*) FROM enterprise_partnerships ep JOIN enterprises e ON e.id=ep.enterprise_id WHERE "
            + cond
        ),
        params,
    )
    rows = db.execute(
        text(
            SELECT_PARTNERSHIP
            + " WHERE "
            + cond
            + " ORDER BY ep.created_at DESC, ep.id DESC OFFSET :offset LIMIT :limit"
        ),
        params,
    ).mappings()
    return [_row_to_dict(r) for r in rows], total


# ---------------------------------------------------------------------------
# Create
# ---------------------------------------------------------------------------


def create_partnership(db, principal, payload):
    """TRAINING tạo liên kết enterprise_partnerships (PENDING) gửi Khoa duyệt.

    Nếu tax_code đã có enterprise, tái dùng nếu tên/địa chỉ khớp (không ghi đè).
    Không tạo account DN, không thêm thành viên.
    """
    lock_actor(db, principal)
    _require_training(principal)

    reference_no = payload.reference_no.strip()
    valid_from: date = payload.valid_from
    valid_to: date = payload.valid_to

    # Serialize theo tax_code để tránh race tạo enterprise trùng.
    tax_code = payload.tax_code.upper().strip() if payload.tax_code else None
    if tax_code:
        db.execute(
            text("SELECT pg_advisory_xact_lock(hashtextextended(:key,0))"),
            {"key": "partner-tax:" + tax_code},
        )
    # Tìm/tạo enterprise
    if tax_code:
        enterprise = (
            db.execute(
                text("SELECT * FROM enterprises WHERE tax_code=:tax FOR UPDATE"),
                {"tax": tax_code},
            )
            .mappings()
            .first()
        )
    else:
        enterprise = None

    if enterprise:
        if (
            enterprise["legal_name"].strip().casefold() != payload.enterprise_name.casefold()
            or enterprise["status"] != "ACTIVE"
        ):
            raise DomainError(
                409,
                "ENTERPRISE_IDENTITY",
                "Mã số thuế đã có thông tin khác hoặc đơn vị không hoạt động; cần đối chiếu",
            )
        enterprise_id = enterprise["id"]
    else:
        enterprise_id = db.scalar(
            text(
                """INSERT INTO enterprises(tax_code,legal_name,address,website,email,phone,contact_person,status)
                VALUES(:tax,:name,:address,:website,:email,:phone,:contact,'ACTIVE')
                RETURNING id"""
            ),
            {
                "tax": tax_code,
                "name": payload.enterprise_name,
                "address": payload.address or "",
                "website": payload.website or None,
                "email": payload.contact_email or None,
                "phone": payload.contact_phone or None,
                "contact": payload.contact_name or None,
            },
        )

    # Kiểm trùng reference_no cho cùng enterprise
    if db.scalar(
        text(
            "SELECT EXISTS(SELECT 1 FROM enterprise_partnerships WHERE enterprise_id=:eid AND reference_no=:ref)"
        ),
        {"eid": enterprise_id, "ref": reference_no},
    ):
        raise DomainError(
            409, "DUPLICATE_REFERENCE", "Mã tham chiếu đã tồn tại cho doanh nghiệp này"
        )

    # Kiểm file hợp đồng nếu có
    doc_file_id = payload.document_file_id
    if doc_file_id:
        file = (
            db.execute(
                text("SELECT * FROM files WHERE id=:id FOR UPDATE"),
                {"id": doc_file_id},
            )
            .mappings()
            .first()
        )
        if not file or file["status"] != "READY" or file["scanned_at"] is None:
            raise DomainError(
                409, "FILE_NOT_READY", "File hợp đồng chưa quét đạt hoặc không tồn tại"
            )
        if file["mime_type"] not in {
            "application/pdf",
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        }:
            raise DomainError(422, "DOC_TYPE", "Hợp đồng phải là file PDF hoặc DOCX")

    partnership_id = uuid4()
    db.execute(
        text(
            """INSERT INTO enterprise_partnerships(id,enterprise_id,reference_no,signed_at,valid_from,valid_to,status,document_file_id)
            VALUES(:id,:eid,:ref,:signed,:from,:to,'PENDING',:doc)"""
        ),
        {
            "id": partnership_id,
            "eid": enterprise_id,
            "ref": reference_no,
            "signed": payload.signed_at,
            "from": valid_from,
            "to": valid_to,
            "doc": str(doc_file_id) if doc_file_id else None,
        },
    )
    _audit(
        db,
        principal,
        partnership_id,
        "PARTNERSHIP_CREATED",
        None,
        {
            "status": "PENDING",
            "reference_no": reference_no,
            "enterprise_id": str(enterprise_id),
            "valid_from": valid_from.isoformat(),
            "valid_to": valid_to.isoformat(),
        },
        payload.reason,
    )
    _notify_role_users(
        db,
        "FACULTY",
        "PARTNERSHIP_PENDING_APPROVAL",
        f"Có đối tác doanh nghiệp mới chờ Khoa duyệt: {payload.enterprise_name}",
        {
            "partnership_id": str(partnership_id),
            "enterprise_name": payload.enterprise_name,
            "reference_no": reference_no,
            "status": "PENDING",
            "link": "/faculty/partnerships",
        },
    )
    result = _row_to_dict(_get_partnership(db, partnership_id))
    db.commit()
    return result


# ---------------------------------------------------------------------------
# Approve (PENDING → ACTIVE)
# ---------------------------------------------------------------------------


def approve_partnership(db, principal, partnership_id, payload):
    """FACULTY duyệt và kích hoạt liên kết: PENDING → ACTIVE."""
    lock_actor(db, principal)
    _require_faculty(principal)

    before = _get_partnership(db, partnership_id, lock=True)
    if _row_to_dict(before)["revision"] != payload.expected_revision:
        raise DomainError(409, "STALE_PARTNERSHIP", "Liên kết đã thay đổi; tải lại trước khi duyệt")
    if before["status"] != "PENDING":
        raise DomainError(
            409,
            "INVALID_TRANSITION",
            f"Chỉ duyệt liên kết ở trạng thái PENDING (hiện: {before['status']})",
        )
    if before["valid_to"] < date.today():
        raise DomainError(409, "PARTNERSHIP_EXPIRED", "Liên kết đã hết hiệu lực, không thể duyệt")
    creator = db.scalar(
        text(
            "SELECT actor_id FROM audit_logs WHERE entity='enterprise_partnerships' AND entity_id=:id AND action='PARTNERSHIP_CREATED' ORDER BY created_at LIMIT 1"
        ),
        {"id": partnership_id},
    )
    if creator == principal.user_id:
        raise DomainError(403, "SELF_APPROVAL", "Người tạo liên kết không được tự duyệt")
    # Kiểm enterprise vẫn hoạt động
    enterprise_status = db.scalar(
        text("SELECT status FROM enterprises WHERE id=:id FOR UPDATE"),
        {"id": before["enterprise_id"]},
    )
    if enterprise_status != "ACTIVE":
        raise DomainError(409, "ENTERPRISE_INACTIVE", "Đơn vị hiện không còn hoạt động")

    db.execute(
        text(
            """UPDATE enterprise_partnerships
               SET status='ACTIVE', verified_by=:actor, verified_at=now(), updated_at=now()
               WHERE id=:id"""
        ),
        {"id": partnership_id, "actor": principal.user_id},
    )
    _audit(
        db,
        principal,
        partnership_id,
        "PARTNERSHIP_APPROVED",
        {"status": "PENDING"},
        {"status": "ACTIVE"},
        payload.reason,
    )
    _notify_role_users(
        db,
        "TRAINING",
        "PARTNERSHIP_APPROVED",
        f"Đối tác doanh nghiệp đã được Khoa duyệt ACTIVE: {before['enterprise_name']}",
        {
            "partnership_id": str(partnership_id),
            "enterprise_name": before["enterprise_name"],
            "reference_no": before["reference_no"],
            "status": "ACTIVE",
            "link": "/training/partnerships",
        },
        extra_recipient_id=creator,
    )
    result = _row_to_dict(_get_partnership(db, partnership_id))
    db.commit()
    return result


# ---------------------------------------------------------------------------
# Invite enterprise member
# ---------------------------------------------------------------------------


def _ensure_enterprise_role(db, user_id, bump_authz: bool):
    role_id = db.scalar(text("SELECT id FROM roles WHERE code='ENTERPRISE'"))
    if not role_id:
        return
    exists = db.scalar(
        text(
            "SELECT id FROM user_roles WHERE user_id=:uid AND role_id=:rid AND faculty_id IS NULL AND offering_id IS NULL"
        ),
        {"uid": user_id, "rid": role_id},
    )
    if not exists:
        db.execute(
            text(
                """INSERT INTO user_roles(user_id, role_id)
                   VALUES(:uid, :rid)"""
            ),
            {"uid": user_id, "rid": role_id},
        )
        if bump_authz:
            db.execute(
                text("UPDATE users SET authz_version=authz_version+1 WHERE id=:uid"),
                {"uid": user_id},
            )


def _find_or_create_invited_user(db, payload):
    if payload.user_id is not None:
        target = (
            db.execute(
                text("SELECT * FROM users WHERE id=:uid FOR UPDATE"),
                {"uid": payload.user_id},
            )
            .mappings()
            .first()
        )
        if not target:
            raise DomainError(404, "USER_NOT_FOUND", "Không tìm thấy tài khoản")
        return dict(target), False

    email = str(payload.email).strip().lower()
    target = (
        db.execute(
            text("SELECT * FROM users WHERE lower(email)=:email FOR UPDATE"),
            {"email": email},
        )
        .mappings()
        .first()
    )
    if target:
        return dict(target), True

    if payload.username:
        requested = payload.username.strip()
        if db.scalar(text("SELECT id FROM users WHERE lower(username)=:u"), {"u": requested.lower()}):
            raise DomainError(409, "USERNAME_TAKEN", "Tên tài khoản đã tồn tại, vui lòng chọn tên khác")
        username = requested
    else:
        base_username = email.split("@", 1)[0][:40] or "enterprise"
        username = base_username
        if db.scalar(text("SELECT id FROM users WHERE lower(username)=:u"), {"u": username.lower()}):
            username = f"{base_username}_{uuid4().hex[:6]}"
    uid = db.scalar(
        text(
            """INSERT INTO users(username, email, status)
               VALUES(:username, :email, 'INVITED')
               RETURNING id"""
        ),
        {"username": username, "email": email},
    )
    _ensure_enterprise_role(db, uid, bump_authz=False)
    created = (
        db.execute(text("SELECT * FROM users WHERE id=:uid"), {"uid": uid})
        .mappings()
        .one()
    )
    return dict(created), True


def invite_member(db, principal, partnership_id, payload):
    """TRAINING/FACULTY mời tài khoản hoặc email thành thành viên DN qua SMTP.

    - Nếu truyền user_id: giữ nguyên kiểm tra user ACTIVE/INVITED.
    - Nếu truyền email: tìm theo email hoặc tạo tài khoản INVITED + vai trò ENTERPRISE.
    - Tạo token kích hoạt thật trong auth_action_tokens và gửi link /account/activate.
    - Chỉ ghi DB (commit) khi SMTP thành công; lỗi SMTP sẽ rollback toàn bộ.
    """
    lock_actor(db, principal)
    _require_training(principal)

    partnership = _get_partnership(db, partnership_id, lock=False)
    if partnership["status"] != "ACTIVE":
        raise DomainError(
            409,
            "PARTNERSHIP_NOT_ACTIVE",
            "Chỉ mời thành viên cho liên kết đang ACTIVE",
        )

    # Khóa partnership dưới lock thứ tự cố định
    db.execute(
        text("SELECT id FROM enterprise_partnerships WHERE id=:id FOR UPDATE"),
        {"id": partnership_id},
    )

    target, via_email = _find_or_create_invited_user(db, payload)
    if target["status"] not in {"ACTIVE", "INVITED"}:
        raise DomainError(409, "USER_INACTIVE", "Tài khoản cần ở trạng thái ACTIVE hoặc INVITED")
    if via_email:
        _ensure_enterprise_role(db, target["id"], bump_authz=(target["status"] == "ACTIVE"))

    # Không thêm thành viên đã có hoặc vượt quá 1 tài khoản / doanh nghiệp
    existing = db.scalar(
        text("SELECT id FROM enterprise_members WHERE enterprise_id=:eid AND user_id=:uid"),
        {"eid": partnership["enterprise_id"], "uid": target["id"]},
    )
    if existing:
        raise DomainError(409, "ALREADY_MEMBER", "Người dùng đã là thành viên của doanh nghiệp này")
    other_member = db.scalar(
        text("SELECT id FROM enterprise_members WHERE enterprise_id=:eid LIMIT 1"),
        {"eid": partnership["enterprise_id"]},
    )
    if other_member:
        raise DomainError(
            409,
            "ENTERPRISE_ACCOUNT_EXISTS",
            "Mỗi doanh nghiệp liên kết chỉ được cấp tối đa 1 tài khoản truy cập",
        )

    member_id = uuid4()
    db.execute(
        text(
            """INSERT INTO enterprise_members(id,enterprise_id,user_id,member_role,active,invited_at)
               VALUES(:id,:eid,:uid,:role,false,now())"""
        ),
        {
            "id": member_id,
            "eid": partnership["enterprise_id"],
            "uid": target["id"],
            "role": payload.member_role,
        },
    )

    from app.core.config import get_settings

    settings = get_settings()
    if target["status"] == "INVITED":
        raw_token = action_token(db, target["id"], "ACCOUNT_INVITE", minutes=2 * 24 * 60)
        db.execute(
            text(
                "UPDATE auth_action_tokens SET metadata_json=CAST(:meta AS jsonb) WHERE token_hash=:hash"
            ),
            {
                "meta": json.dumps({"enterprise_member_id": str(member_id)}),
                "hash": digest_token(raw_token),
            },
        )
        invite_link = f"{settings.web_origin}/account/activate?{urlencode({'token': raw_token})}"
    else:
        raw_token = action_token(db, target["id"], "VERIFY_EMAIL", minutes=2 * 24 * 60)
        db.execute(
            text(
                "UPDATE auth_action_tokens SET metadata_json=CAST(:meta AS jsonb) WHERE token_hash=:hash"
            ),
            {
                "meta": json.dumps(
                    {
                        "enterprise_member_id": str(member_id),
                        "kind": "ENTERPRISE_MEMBER_ACTIVATE",
                    }
                ),
                "hash": digest_token(raw_token),
            },
        )
        invite_link = (
            f"{settings.web_origin}/account/activate?"
            + urlencode({"mode": "enterprise-activate", "token": raw_token})
        )

    contact_line = (
        f"- Người đại diện: {partnership['contact_person']}\n"
        if partnership.get("contact_person")
        else ""
    )
    account_details = (
        f"Thông tin tài khoản đăng nhập hệ thống ({partnership['enterprise_name']}):\n"
        f"{contact_line}"
        f"- Tên tài khoản: {target['username']}\n"
        f"- Email đăng nhập: {target['email']}\n"
        f"- Vai trò tại doanh nghiệp: {payload.member_role}\n\n"
        "Bạn có thể sử dụng Tên tài khoản hoặc Email ở trên để đăng nhập sau khi kích hoạt và đổi mật khẩu."
    )

    try:
        send_action_email(
            recipient=target["email"],
            subject=f"Cấp tài khoản doanh nghiệp đối tác: {partnership['enterprise_name']}",
            link=invite_link,
            details=account_details,
        )
    except DomainError:
        db.rollback()
        raise
    except Exception as exc:
        db.rollback()
        raise DomainError(
            503, "MAIL_FAILED", "Không gửi được email mời; chưa thêm thành viên"
        ) from exc

    _audit(
        db,
        principal,
        partnership_id,
        "ENTERPRISE_MEMBER_INVITED",
        None,
        {
            "user_id": str(target["id"]),
            "enterprise_id": str(partnership["enterprise_id"]),
            "member_role": payload.member_role,
        },
        f"Mời thành viên {payload.member_role}",
    )
    db.commit()
    return {
        "invited": True,
        "member_id": str(member_id),
        "enterprise_id": str(partnership["enterprise_id"]),
        "username": str(target["username"]),
        "email": str(target["email"]),
        "message": f"Đã gửi thông tin tài khoản ({target['username']}) và link kích hoạt tới {target['email']}",
    }


def activate_member(db, token: str):
    """Kích hoạt thành viên doanh nghiệp cho tài khoản đã ACTIVE thông qua token email."""
    hashed = digest_token(token)
    action = (
        db.execute(
            text(
                """SELECT * FROM auth_action_tokens
                   WHERE token_hash=:hash AND purpose='VERIFY_EMAIL' FOR UPDATE"""
            ),
            {"hash": hashed},
        )
        .mappings()
        .first()
    )
    invalid = DomainError(400, "INVALID_ACTION_TOKEN", "Liên kết kích hoạt không hợp lệ hoặc đã hết hạn")
    if not action or action["used_at"] is not None:
        raise invalid
    expired = db.scalar(text("SELECT :exp <= now()"), {"exp": action["expires_at"]})
    if expired:
        raise invalid
    meta = action["metadata_json"] or {}
    member_id = meta.get("enterprise_member_id")
    if meta.get("kind") != "ENTERPRISE_MEMBER_ACTIVATE" or not member_id:
        raise invalid

    user = (
        db.execute(text("SELECT * FROM users WHERE id=:uid FOR UPDATE"), {"uid": action["user_id"]})
        .mappings()
        .first()
    )
    if not user or user["status"] != "ACTIVE":
        raise invalid

    member = (
        db.execute(
            text("SELECT * FROM enterprise_members WHERE id=CAST(:mid AS uuid) AND user_id=:uid FOR UPDATE"),
            {"mid": member_id, "uid": action["user_id"]},
        )
        .mappings()
        .first()
    )
    if not member:
        raise invalid

    db.execute(
        text("UPDATE enterprise_members SET active=true, updated_at=now() WHERE id=:mid"),
        {"mid": member["id"]},
    )
    db.execute(
        text("UPDATE auth_action_tokens SET used_at=now() WHERE id=:id"),
        {"id": action["id"]},
    )
    db.execute(
        text(
            """INSERT INTO audit_logs(actor_id,entity,entity_id,action,after_json)
               VALUES(:actor,'enterprise_members',:id,'ENTERPRISE_MEMBER_ACTIVATED',
                      CAST(:after AS jsonb))"""
        ),
        {
            "actor": action["user_id"],
            "id": member["id"],
            "after": json.dumps({"enterprise_id": str(member["enterprise_id"]), "active": True}),
        },
    )
    db.commit()
    return {"activated": True, "enterprise_id": str(member["enterprise_id"])}
