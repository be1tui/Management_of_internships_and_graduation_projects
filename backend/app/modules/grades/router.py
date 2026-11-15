from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.permissions import Principal, require_role
from app.db.session import get_db
from app.modules.grades import schemas, service

router = APIRouter(prefix="/api/v1", tags=["grades"])


@router.get("/grades/me")
def my_grades(
    principal: Principal = Depends(require_role("STUDENT")),
    db: Session = Depends(get_db),
):
    return {"data": service.my_grades(db, principal)}


@router.post("/grades/{grade_id}/appeals", status_code=201)
def submit_appeal(
    grade_id: UUID,
    payload: schemas.GradeAppealCreate,
    principal: Principal = Depends(require_role("STUDENT")),
    db: Session = Depends(get_db),
):
    return {"data": service.submit_appeal(db, principal, grade_id, payload)}
