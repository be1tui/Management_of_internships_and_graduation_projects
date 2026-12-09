from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.pagination import Page
from app.core.permissions import Principal, require_principal
from app.db.session import get_db
from app.modules.defenses import minutes_formatter, service
from app.modules.defenses.schemas import (
    CouncilScoreCreate,
    DefenseMinutesSave,
    PanelCreate,
    ScheduleCreate,
    ScheduleReschedule,
)

router = APIRouter(prefix="/api/v1/defense", tags=["defense"])


@router.get("/offerings")
def list_offerings(
    include_archived: bool = Query(default=False),
    principal: Principal = Depends(require_principal),
    db: Session = Depends(get_db),
):
    return {"data": service.list_offerings(db, principal, include_archived=include_archived)}


@router.get("/panels")
def list_panels(
    page: Annotated[Page, Query()],
    offering_id: UUID | None = Query(default=None),
    include_archived: bool = Query(default=False),
    principal: Principal = Depends(require_principal),
    db: Session = Depends(get_db),
):
    rows, total = service.list_panels(
        db, principal, page, offering_id=offering_id, include_archived=include_archived
    )
    return {"data": rows, "meta": page.meta(total)}


@router.post("/panels", status_code=201)
def create_panel(
    payload: PanelCreate,
    principal: Principal = Depends(require_principal),
    db: Session = Depends(get_db),
):
    return {"data": service.create_panel(db, principal, payload)}


@router.get("/schedules")
def list_schedules(
    page: Annotated[Page, Query()],
    scope: Literal["council", "student", "faculty"] = "faculty",
    offering_id: UUID | None = Query(default=None),
    include_archived: bool = Query(default=False),
    principal: Principal = Depends(require_principal),
    db: Session = Depends(get_db),
):
    rows, total = service.list_schedules(
        db, principal, scope, page, offering_id=offering_id, include_archived=include_archived
    )
    return {"data": rows, "meta": page.meta(total)}


@router.post("/schedules", status_code=201)
def create_schedule(
    payload: ScheduleCreate,
    principal: Principal = Depends(require_principal),
    db: Session = Depends(get_db),
):
    return {"data": service.create_schedule(db, principal, payload)}


@router.patch("/schedules/{schedule_id}/reschedule")
def reschedule(
    schedule_id: UUID,
    payload: ScheduleReschedule,
    principal: Principal = Depends(require_principal),
    db: Session = Depends(get_db),
):
    return {"data": service.reschedule(db, principal, schedule_id, payload)}


@router.post("/schedules/{schedule_id}/scores", status_code=201)
def submit_council_score(
    schedule_id: UUID,
    payload: CouncilScoreCreate,
    principal: Principal = Depends(require_principal),
    db: Session = Depends(get_db),
):
    return {"data": service.submit_council_score(db, principal, schedule_id, payload)}


@router.post("/schedules/{schedule_id}/minutes", status_code=201)
def save_minutes(
    schedule_id: UUID,
    payload: DefenseMinutesSave,
    principal: Principal = Depends(require_principal),
    db: Session = Depends(get_db),
):
    return {"data": service.save_minutes(db, principal, schedule_id, payload)}


@router.patch("/schedules/{schedule_id}/close")
def close_session(
    schedule_id: UUID,
    principal: Principal = Depends(require_principal),
    db: Session = Depends(get_db),
):
    return {"data": service.close_session(db, principal, schedule_id)}


@router.get("/schedules/{schedule_id}/official-minutes")
def official_minutes(
    schedule_id: UUID,
    principal: Principal = Depends(require_principal),
    db: Session = Depends(get_db),
):
    return {"data": minutes_formatter.get_official_minutes(db, principal, schedule_id)}
