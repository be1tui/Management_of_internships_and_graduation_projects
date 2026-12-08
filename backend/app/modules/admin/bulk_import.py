"""Admin Excel/CSV bulk user & multi-role import."""

from __future__ import annotations

import csv
import io
import json
import re
from xml.etree.ElementTree import ParseError
from zipfile import BadZipFile, ZipFile

from defusedxml.common import DefusedXmlException
from openpyxl import Workbook, load_workbook
from openpyxl.utils.exceptions import InvalidFileException
from pydantic import EmailStr, TypeAdapter, ValidationError
from sqlalchemy import text

from app.core.exceptions import DomainError
from app.modules.admin.role_service import validate_scope
from app.modules.admin.schemas import RoleGrant
from app.modules.admin.service import require_admin_after_lock, send_invite
from app.modules.auth.service import audit

ALLOWED_ROLES = {"ADMIN", "TRAINING", "FACULTY", "ADVISOR", "REVIEWER", "PANEL"}
STAFF_ROLES = {"FACULTY", "ADVISOR", "REVIEWER", "PANEL"}
EMAIL_ADAPTER = TypeAdapter(EmailStr)
MAX_BYTES = 2 * 1024 * 1024
MAX_ROWS = 500
MAX_COLS = 11

TEMPLATE_HEADERS = [
    "username",
    "email",
    "full_name",
    "roles",
    "faculty_code",
    "offering_code",
    "staff_code",
    "title",
    "phone",
    "max_supervisions",
    "expertise",
]


def build_template_xlsx() -> bytes:
    """Generate a sample .xlsx template for Admin multi-role user import."""
    wb = Workbook()
    ws = wb.active
    ws.title = "TaiKhoan_VaiTro"
    ws.append(TEMPLATE_HEADERS)
    ws.append(
        [
            "gv.an.nguyen",
            "an.nguyen@truong.edu.vn",
            "Nguyễn Văn An",
            "ADVISOR;REVIEWER;PANEL",
            "CNTT",
            "",
            "GV001",
            "TS.",
            "0912345678",
            "10",
            "Trí tuệ nhân tạo",
        ]
    )
    ws.append(
        [
            "daotao.binh.tran",
            "binh.tran@truong.edu.vn",
            "Trần Thị Bình",
            "TRAINING",
            "",
            "",
            "",
            "ThS.",
            "0987654321",
            "",
            "Quản lý đào tạo",
        ]
    )
    for row in ws.iter_rows(min_row=1, max_row=3, max_col=MAX_COLS):
        for cell in row:
            cell.number_format = "@"
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


def _cell_str(value) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return ""
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value).strip()


def _decode_csv(content: bytes) -> str:
    for encoding in ("utf-8-sig", "utf-16", "cp1258", "cp1252"):
        try:
            return content.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise UnicodeError("Unsupported CSV encoding")


def _parse_rows(filename: str, content: bytes) -> list[tuple[int, list[str]]]:
    if not content or len(content) > MAX_BYTES:
        raise DomainError(422, "IMPORT_SIZE", "File import phải từ 1 byte đến 2 MB")
    raw_rows: list[tuple[int, list[str]]] = []
    try:
        lower = filename.lower()
        if lower.endswith(".csv"):
            reader = csv.reader(io.StringIO(_decode_csv(content)), strict=True)
            for idx, line in enumerate(reader, 1):
                cells = [c.strip() for c in line]
                while len(cells) > MAX_COLS and not cells[-1]:
                    cells.pop()
                if not cells or not any(cells):
                    continue
                if len(cells) > MAX_COLS:
                    raise ValueError("Too many columns")
                if len(raw_rows) >= MAX_ROWS + 1:
                    raise ValueError("Too many rows")
                raw_rows.append((idx, cells))
        elif lower.endswith(".xlsx"):
            with ZipFile(io.BytesIO(content)) as archive:
                entries = archive.infolist()
                if (
                    len(entries) > 2000
                    or sum(item.file_size for item in entries) > 10 * 1024 * 1024
                    or any(item.file_size > max(item.compress_size, 1) * 100 for item in entries)
                ):
                    raise ValueError("Archive exceeds safe expansion limit")
                if any(
                    "vbaProject" in item.filename or "externalLinks/" in item.filename
                    for item in entries
                ):
                    raise ValueError("Macros and external links not accepted")
            book = load_workbook(
                io.BytesIO(content), read_only=True, data_only=False, keep_links=False
            )
            try:
                sheet = book.worksheets[0]
                for idx, cells in enumerate(
                    sheet.iter_rows(max_row=MAX_ROWS + 2, max_col=MAX_COLS + 5), 1
                ):
                    if any(cell.data_type == "f" for cell in cells):
                        raise ValueError("Formula cells are not accepted")
                    vals = [_cell_str(cell.value) for cell in cells]
                    if any(v.startswith("=") for v in vals):
                        raise ValueError("Formula cells are not accepted")
                    while len(vals) > MAX_COLS and not vals[-1]:
                        vals.pop()
                    if not any(vals):
                        continue
                    if len(vals) > MAX_COLS:
                        raise ValueError("Too many columns")
                    if len(raw_rows) >= MAX_ROWS + 1:
                        raise ValueError("Too many rows")
                    raw_rows.append((idx, vals))
            finally:
                book.close()
        else:
            raise ValueError("Only CSV UTF-8 or XLSX is accepted")
    except (
        UnicodeError,
        csv.Error,
        ValueError,
        BadZipFile,
        InvalidFileException,
        IndexError,
        KeyError,
        ParseError,
        DefusedXmlException,
    ) as exc:
        raise DomainError(
            422,
            "IMPORT_FORMAT",
            f"File không hợp lệ: cần CSV UTF-8 hoặc XLSX (tối đa {MAX_COLS} cột, {MAX_ROWS} dòng, không công thức/macro)",
        ) from exc

    if raw_rows and raw_rows[0][1][0].lower() in {"username", "tên đăng nhập"}:
        raw_rows = raw_rows[1:]
    if not raw_rows:
        raise DomainError(422, "IMPORT_EMPTY", "File không có dòng dữ liệu nào")
    return [(idx, (vals + [""] * MAX_COLS)[:MAX_COLS]) for idx, vals in raw_rows]


def _inspect_rows(db, raw_rows: list[tuple[int, list[str]]]):
    faculties = {
        row["code"].upper(): row["id"]
        for row in db.execute(text("SELECT id, code FROM faculties")).mappings()
    }
    offerings = {}
    for row in db.execute(text("SELECT id, name, faculty_id FROM course_offerings")).mappings():
        pair = (row["id"], row["faculty_id"])
        offerings[row["name"].strip().upper()] = pair
        offerings[str(row["id"]).upper()] = pair
    existing_usernames = {
        str(v).lower() for v in db.scalars(text("SELECT username::text FROM users"))
    }
    existing_emails = {str(v).lower() for v in db.scalars(text("SELECT email::text FROM users"))}
    existing_staff = {
        str(v).lower() for v in db.scalars(text("SELECT staff_code::text FROM staff_profiles"))
    }

    seen_usernames: set[str] = set()
    seen_emails: set[str] = set()
    seen_staff: set[str] = set()
    parsed = []

    for line_no, cols in raw_rows:
        (
            username,
            email,
            full_name,
            roles_raw,
            faculty_code,
            offering_code,
            staff_code,
            title,
            phone,
            max_sup_raw,
            expertise,
        ) = cols
        errors: list[str] = []

        if not re.fullmatch(r"[A-Za-z0-9_.-]{3,100}", username):
            errors.append("username cần 3–100 ký tự chữ/số/._-")
        elif username.lower() in existing_usernames or username.lower() in seen_usernames:
            errors.append("username đã tồn tại hoặc bị trùng trong file")
        seen_usernames.add(username.lower())

        try:
            email = str(EMAIL_ADAPTER.validate_python(email))
            if email.lower() in existing_emails or email.lower() in seen_emails:
                errors.append("email đã tồn tại hoặc bị trùng trong file")
            seen_emails.add(email.lower())
        except ValidationError:
            errors.append("email không hợp lệ")

        if len(full_name) < 2 or len(full_name) > 200:
            errors.append("full_name cần từ 2–200 ký tự")

        role_tokens = [
            tok.strip().upper() for tok in re.split(r"[,;|]+", roles_raw) if tok.strip()
        ]
        role_codes = list(dict.fromkeys(role_tokens))
        if not role_codes:
            errors.append("Cần ít nhất 1 vai trò trong cột roles")
        else:
            invalid_roles = [r for r in role_codes if r not in ALLOWED_ROLES]
            if invalid_roles:
                errors.append(
                    f"Vai trò không hợp lệ ở luồng Admin: {', '.join(invalid_roles)}"
                )

        faculty_id = None
        if faculty_code:
            faculty_id = faculties.get(faculty_code.upper())
            if faculty_id is None:
                errors.append(f"Không tìm thấy mã khoa '{faculty_code}'")

        offering_id = None
        if offering_code:
            hit = offerings.get(offering_code.upper())
            if hit is None:
                errors.append(f"Không tìm thấy mã đợt '{offering_code}'")
            else:
                offering_id, off_faculty_id = hit
                if faculty_id is not None and faculty_id != off_faculty_id:
                    errors.append("offering_code không thuộc faculty_code đã chọn")
                faculty_id = off_faculty_id

        needs_staff = any(r in STAFF_ROLES for r in role_codes)
        if needs_staff and faculty_id is None:
            errors.append("Vai trò chuyên môn (FACULTY/ADVISOR/REVIEWER/PANEL) cần faculty_code")

        resolved_staff_code = staff_code or (f"GV_{username[:24]}" if faculty_id else "")
        if staff_code and not re.fullmatch(r"[A-Za-z0-9_.-]{2,30}", staff_code):
            errors.append("staff_code cần 2–30 ký tự chữ/số/._-")
        if staff_code and faculty_id is None:
            errors.append("Có staff_code nhưng chưa có faculty_code")
        if resolved_staff_code:
            if (
                resolved_staff_code.lower() in existing_staff
                or resolved_staff_code.lower() in seen_staff
            ):
                errors.append(f"staff_code '{resolved_staff_code}' đã tồn tại hoặc bị trùng")
            seen_staff.add(resolved_staff_code.lower())

        max_supervisions = None
        if max_sup_raw:
            if not max_sup_raw.isdigit() or not 0 <= int(max_sup_raw) <= 100:
                errors.append("max_supervisions phải là số nguyên 0–100")
            else:
                max_supervisions = int(max_sup_raw)

        parsed.append(
            {
                "line": line_no,
                "username": username,
                "email": email,
                "full_name": full_name,
                "roles": role_codes,
                "faculty_code": faculty_code or None,
                "offering_code": offering_code or None,
                "staff_code": resolved_staff_code or None,
                "title": title or None,
                "phone": phone[:20] if phone else None,
                "max_supervisions": max_supervisions,
                "expertise": expertise or None,
                "faculty_id": faculty_id,
                "offering_id": offering_id,
                "valid": len(errors) == 0,
                "errors": errors,
            }
        )
    return parsed


def import_users_file(
    db, principal, filename: str, content: bytes, *, mode: str = "PREVIEW", reason: str = ""
):
    raw_rows = _parse_rows(filename, content)
    if mode == "PREVIEW":
        rows = _inspect_rows(db, raw_rows)
        for row in rows:
            row.pop("faculty_id", None)
            row.pop("offering_id", None)
        return {
            "mode": "PREVIEW",
            "total_rows": len(rows),
            "valid_count": sum(1 for r in rows if r["valid"]),
            "invalid_count": sum(1 for r in rows if not r["valid"]),
            "rows": rows,
        }

    db.execute(text("SELECT pg_advisory_xact_lock(41770102)"))
    require_admin_after_lock(db, principal)
    rows = _inspect_rows(db, raw_rows)
    if any(not r["valid"] for r in rows):
        raise DomainError(
            422,
            "IMPORT_INVALID",
            "File chứa dòng không hợp lệ. Vui lòng kiểm tra Preview và sửa trước khi Import.",
        )

    imported = 0
    for row in rows:
        grants = [
            RoleGrant(
                role_code=code,
                faculty_id=None if code == "ADMIN" else row["faculty_id"],
                offering_id=None if code == "ADMIN" else row["offering_id"],
            )
            for code in row["roles"]
        ]
        for grant in grants:
            validate_scope(db, grant)

        uid = db.scalar(
            text(
                "INSERT INTO users(username,email,phone,status) VALUES (:name,:email,:phone,'INVITED') RETURNING id"
            ),
            {"name": row["username"], "email": row["email"], "phone": row["phone"]},
        )
        if row["faculty_id"] is not None:
            db.execute(
                text("""
                INSERT INTO staff_profiles(user_id,staff_code,faculty_id,full_name,title,max_supervisions,expertise,phone)
                VALUES (:uid,:code,:faculty,:full_name,:title,:max_sup,:expertise,:phone)
            """),
                {
                    "uid": uid,
                    "code": row["staff_code"],
                    "faculty": row["faculty_id"],
                    "full_name": row["full_name"],
                    "title": row["title"],
                    "max_sup": row["max_supervisions"],
                    "expertise": row["expertise"],
                    "phone": row["phone"],
                },
            )
        for grant in grants:
            assignment_id = db.scalar(
                text(
                    "INSERT INTO user_roles(user_id,role_id,faculty_id,offering_id) "
                    "SELECT :uid,id,:faculty,:offering FROM roles WHERE code=:code RETURNING id"
                ),
                {
                    "uid": uid,
                    "faculty": grant.faculty_id,
                    "offering": grant.offering_id,
                    "code": grant.role_code,
                },
            )
            db.execute(
                text("""INSERT INTO approval_events(entity_type,entity_id,action,actor_id,reason)
                VALUES ('user_roles',:id,'ROLE_GRANTED',:actor,:reason)"""),
                {"id": assignment_id, "actor": principal.user_id, "reason": reason},
            )
            db.execute(
                text("""INSERT INTO audit_logs(actor_id,entity,entity_id,action,after_json)
                VALUES (:actor,'user_roles',:id,'ROLE_GRANTED',CAST(:payload AS jsonb))"""),
                {
                    "actor": principal.user_id,
                    "id": assignment_id,
                    "payload": json.dumps(
                        {
                            "user_id": str(uid),
                            "role_code": grant.role_code,
                            "faculty_id": str(grant.faculty_id) if grant.faculty_id else None,
                            "offering_id": str(grant.offering_id) if grant.offering_id else None,
                            "reason": reason,
                        }
                    ),
                },
            )
        audit(db, principal.user_id, "USER_INVITED", uid)
        send_invite(db, {"id": uid, "email": row["email"]})
        imported += 1

    db.commit()
    return {
        "mode": "COMMIT",
        "imported_count": imported,
        "rows": [
            {
                "line": r["line"],
                "username": r["username"],
                "full_name": r["full_name"],
                "roles": r["roles"],
                "valid": True,
                "errors": [],
            }
            for r in rows
        ],
    }
