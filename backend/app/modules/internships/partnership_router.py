from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.pagination import Page
from app.core.permissions import Principal, require_principal
from app.db.session import get_db
from app.modules.auth.router import require_same_origin
from app.modules.internships import partnership_service as service
from app.modules.internships.partnership_schemas import (
    MemberActivate,
    MemberInvite,
    PartnershipApprove,
    PartnershipCreate,
)

router = APIRouter(prefix="/api/v1/partnerships", tags=["partnerships"])
alias_router = APIRouter(prefix="/api/v1/enterprise-partnerships", tags=["partnerships"])

Status = Literal["DRAFT", "PENDING", "ACTIVE", "SUSPENDED", "EXPIRED", "TERMINATED"]


@router.get("")
@alias_router.get("")
def list_partnerships(
    page: Annotated[Page, Query()],
    search: str | None = Query(None, max_length=200),
    status: Status | None = None,
    principal: Principal = Depends(require_principal),
    db: Session = Depends(get_db),
):
    rows, total = service.list_partnerships(db, principal, page, search, status)
    return {"data": rows, "meta": page.meta(total)}


@router.post("", status_code=201)
@alias_router.post("", status_code=201)
def create_partnership(
    payload: PartnershipCreate,
    principal: Principal = Depends(require_principal),
    db: Session = Depends(get_db),
):
    return {"data": service.create_partnership(db, principal, payload)}


@router.patch("/{partnership_id}/approve")
@alias_router.patch("/{partnership_id}/approve")
def approve_partnership(
    partnership_id: UUID,
    payload: PartnershipApprove,
    principal: Principal = Depends(require_principal),
    db: Session = Depends(get_db),
):
    return {"data": service.approve_partnership(db, principal, partnership_id, payload)}


@router.post("/{partnership_id}/members", status_code=201)
@alias_router.post("/{partnership_id}/invite-member", status_code=201)
def invite_member(
    partnership_id: UUID,
    payload: MemberInvite,
    principal: Principal = Depends(require_principal),
    db: Session = Depends(get_db),
):
    return {"data": service.invite_member(db, principal, partnership_id, payload)}


@router.post("/activate-member", dependencies=[Depends(require_same_origin)])
@alias_router.post("/activate-member", dependencies=[Depends(require_same_origin)])
def activate_member(
    payload: MemberActivate,
    db: Session = Depends(get_db),
):
    return {"data": service.activate_member(db, payload.token)}
