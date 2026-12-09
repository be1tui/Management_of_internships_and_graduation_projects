from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.orm import Session

from app.core.permissions import Principal, require_principal
from app.db.session import get_db
from app.modules.reports import service

router = APIRouter(prefix="/api/v1/reports", tags=["reports"])


@router.get("/internships.csv")
def internships_csv(
    offering_id: UUID | None = Query(None),
    include_archived: bool = Query(False),
    principal: Principal = Depends(require_principal),
    db: Session = Depends(get_db),
):
    content = service.export_internships_csv(
        db, principal, offering_id=offering_id, include_archived=include_archived
    )
    return Response(
        content=content,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="internships-report.csv"'},
    )


@router.get("/thesis-progress.csv")
def thesis_progress_csv(
    offering_id: UUID | None = Query(None),
    include_archived: bool = Query(False),
    principal: Principal = Depends(require_principal),
    db: Session = Depends(get_db),
):
    content = service.export_thesis_progress_csv(
        db, principal, offering_id=offering_id, include_archived=include_archived
    )
    return Response(
        content=content,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="thesis-progress-report.csv"'},
    )


@router.get("/grades.csv")
def grades_csv(
    offering_id: UUID | None = Query(None),
    include_archived: bool = Query(False),
    principal: Principal = Depends(require_principal),
    db: Session = Depends(get_db),
):
    content = service.export_grades_csv(
        db, principal, offering_id=offering_id, include_archived=include_archived
    )
    return Response(
        content=content,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="final-grades-report.csv"'},
    )


@router.get("/clo-plo")
def clo_plo_report(
    offering_id: UUID | None = Query(None),
    include_archived: bool = Query(False),
    principal: Principal = Depends(require_principal),
    db: Session = Depends(get_db),
):
    return {
        "data": service.get_clo_plo_report(
            db, principal, offering_id=offering_id, include_archived=include_archived
        )
    }


@router.get("/clo-plo.csv")
def clo_plo_csv(
    offering_id: UUID | None = Query(None),
    include_archived: bool = Query(False),
    principal: Principal = Depends(require_principal),
    db: Session = Depends(get_db),
):
    content = service.export_clo_plo_csv(
        db, principal, offering_id=offering_id, include_archived=include_archived
    )
    return Response(
        content=content,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="clo-plo-report.csv"'},
    )
