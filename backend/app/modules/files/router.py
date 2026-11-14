from typing import Annotated, Literal
from urllib.parse import quote
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, Query, Response, UploadFile
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.pagination import Page
from app.core.permissions import Principal, require_principal
from app.db.session import get_db
from app.modules.files import service

router = APIRouter(prefix="/api/v1/files", tags=["files"])


@router.post("/upload", status_code=201)
def upload(
    file: Annotated[UploadFile, File()],
    category: Annotated[
        Literal["CV", "TOPIC_DOCX", "COMPANY_FORM", "REPORT", "WEEKLY_EVIDENCE", "AVATAR"], Form()
    ],
    principal: Principal = Depends(require_principal),
    db: Session = Depends(get_db),
):
    content = file.file.read(30 * 1024 * 1024 + 1)
    return {
        "data": service.upload(
            db, principal, file.filename or "", file.content_type, content, category
        )
    }


@router.get("")
def files(
    page: Annotated[Page, Query()],
    principal: Principal = Depends(require_principal),
    db: Session = Depends(get_db),
):
    params = {"uid": principal.user_id, "offset": page.offset, "limit": page.page_size}
    total = db.scalar(text("SELECT count(*) FROM files WHERE owner_id=:uid"), params)
    rows = db.execute(
        text(
            f"SELECT {service.PUBLIC_FIELDS} FROM files WHERE owner_id=:uid ORDER BY created_at DESC,id OFFSET :offset LIMIT :limit"
        ),
        params,
    ).mappings()
    return {"data": [dict(r) for r in rows], "meta": page.meta(total)}


@router.get("/{file_id}")
def metadata(
    file_id: UUID, principal: Principal = Depends(require_principal), db: Session = Depends(get_db)
):
    return {"data": service.dto(service.readable(db, principal, file_id))}


@router.post("/{file_id}/scan")
def rescan(
    file_id: UUID, principal: Principal = Depends(require_principal), db: Session = Depends(get_db)
):
    return {"data": service.scan_file(db, principal, file_id)}


@router.get("/{file_id}/download")
def download(
    file_id: UUID, principal: Principal = Depends(require_principal), db: Session = Depends(get_db)
):
    return {"data": service.download_ticket(db, principal, file_id)}


@router.get("/{file_id}/content")
def content(file_id: UUID, ticket: str = Query(max_length=4096), db: Session = Depends(get_db)):
    row, data = service.content_by_ticket(db, file_id, ticket)
    disposition = (
        "inline"
        if row["mime_type"] in {"application/pdf", "image/png", "image/jpeg", "image/webp"}
        else "attachment"
    )
    return Response(
        data,
        media_type=row["mime_type"],
        headers={
            "Content-Disposition": f"{disposition}; filename*=UTF-8''{quote(row['original_name'] or 'download', safe='')}",
            "Cache-Control": "private, no-store",
            "Referrer-Policy": "no-referrer",
            "Content-Security-Policy": "sandbox",
        },
    )
