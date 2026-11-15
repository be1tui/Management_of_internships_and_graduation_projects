"""Partnership service: tạo, duyệt và mời thành viên doanh nghiệp PARTNER.

Chỉ TRAINING (toàn trường hoặc đúng khoa) thực hiện.
Không tạo tài khoản DN ngoài quy trình invite.
Không ADMIN bypass.
"""

import json
from datetime import date
from uuid import uuid4

from sqlalchemy import text

from app.core.exceptions import DomainError
from app.core.mail import send_action_email
from app.core.permissions import lock_actor
from app.modules.academic.catalog_changes import with_revision
from app.modules.admin.service import search_pattern

# ---------------------------------------------------------------------------
# Shared helpers
# ---------------------------------------------------------------------------


def _require_training(principal):
    """Cần TRAINING (toàn trường hoặc một khoa) — không ADMIN bypass."""
    if not principal.has_role("TRAINING"):
        raise DomainError(403, "FORBIDDEN", "Cần vai trò Đào tạo để quản lý liên kết doanh nghiệp")


SELECT_PARTNERSHIP = """
SELECT ep.*,
    e.legal_name enterprise_name, e.tax_code enterprise_tax_code,
    e.address enterprise_address, e.website enterprise_website,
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
    _require_training(principal)
    # enterprise_partnerships không có offering/khoa; mọi TRAINING được đọc, role khác bị chặn.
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
    """TRAINING tạo liên kết enterprise_partnerships.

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
    result = _row_to_dict(_get_partnership(db, partnership_id))
    db.commit()
    return result


# ---------------------------------------------------------------------------
# Approve (PENDING → ACTIVE)
# ---------------------------------------------------------------------------


def approve_partnership(db, principal, partnership_id, payload):
    """TRAINING duyệt liên kết: PENDING → ACTIVE."""
    lock_actor(db, principal)
    _require_training(principal)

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
    result = _row_to_dict(_get_partnership(db, partnership_id))
    db.commit()
    return result


# ---------------------------------------------------------------------------
# Invite enterprise member
# ---------------------------------------------------------------------------


def invite_member(db, principal, partnership_id, payload):
    """TRAINING mời tài khoản thành thành viên DN qua SMTP.

    Người được mời phải là user ACTIVE/INVITED chưa có trong enterprise_members.
    Chỉ ghi enterprise_members khi SMTP thành công; không tạo account mới.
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

    # Tìm user được mời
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
    if target["status"] not in {"ACTIVE", "INVITED"}:
        raise DomainError(409, "USER_INACTIVE", "Tài khoản cần ở trạng thái ACTIVE hoặc INVITED")

    # Không thêm thành viên đã có
    existing = db.scalar(
        text("SELECT id FROM enterprise_members WHERE enterprise_id=:eid AND user_id=:uid"),
        {"eid": partnership["enterprise_id"], "uid": payload.user_id},
    )
    if existing:
        raise DomainError(409, "ALREADY_MEMBER", "Người dùng đã là thành viên của doanh nghiệp này")

    # Gửi email trước; nếu lỗi thì rollback, không ghi DB thành công giả.
    from app.core.config import get_settings

    settings = get_settings()
    invite_link = f"{settings.web_origin}/enterprise/activate"

    try:
        send_action_email(
            recipient=target["email"],
            subject=f"Lời mời tham gia doanh nghiệp đối tác: {partnership['enterprise_name']}",
            link=invite_link,
        )
    except DomainError:
        raise
    except Exception as exc:
        raise DomainError(
            503, "MAIL_FAILED", "Không gửi được email mời; chưa thêm thành viên"
        ) from exc

    member_id = uuid4()
    db.execute(
        text(
            """INSERT INTO enterprise_members(id,enterprise_id,user_id,member_role,active,invited_at)
               VALUES(:id,:eid,:uid,:role,false,now())"""
        ),
        {
            "id": member_id,
            "eid": partnership["enterprise_id"],
            "uid": payload.user_id,
            "role": payload.member_role,
        },
    )
    _audit(
        db,
        principal,
        partnership_id,
        "ENTERPRISE_MEMBER_INVITED",
        None,
        {
            "user_id": str(payload.user_id),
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
    }
