from fastapi import APIRouter, Depends, Response
from sqlalchemy.orm import Session

from app.core.permissions import Principal, require_principal
from app.db.session import get_db
from app.modules.reports import service

router = APIRouter(prefix="/api/v1/reports", tags=["reports"])


@router.get("/internships.csv")
def internships_csv(
    principal: Principal = Depends(require_principal),
    db: Session = Depends(get_db),
):
    content = service.export_internships_csv(db, principal)
    return Response(
        content=content,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="internships-report.csv"'},
    )


@router.get("/thesis-progress.csv")
def thesis_progress_csv(
    principal: Principal = Depends(require_principal),
    db: Session = Depends(get_db),
):
    content = service.export_thesis_progress_csv(db, principal)
    return Response(
        content=content,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="thesis-progress-report.csv"'},
    )


@router.get("/grades.csv")
def grades_csv(
    principal: Principal = Depends(require_principal),
    db: Session = Depends(get_db),
):
    content = service.export_grades_csv(db, principal)
    return Response(
        content=content,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="final-grades-report.csv"'},
    )
