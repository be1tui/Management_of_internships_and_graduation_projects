from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.permissions import Principal, require_principal
from app.db.session import get_db
from app.modules.dashboard import service

router = APIRouter(prefix="/api/v1/dashboard", tags=["dashboard"])


@router.get("/{role}")
def get_role_dashboard(
    role: str,
    principal: Principal = Depends(require_principal),
    db: Session = Depends(get_db),
):
    return {"data": service.get_dashboard(db, principal, role)}
