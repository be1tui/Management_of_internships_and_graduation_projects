from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse
from minio import Minio
from sqlalchemy import text
from sqlalchemy.orm import Session
from urllib3 import PoolManager
from urllib3.util import Timeout

from app.core.config import get_settings
from app.db.revision import migration_heads
from app.db.session import get_db

router = APIRouter(tags=["health"])


def check_storage():
    settings = get_settings()
    client = Minio(
        settings.storage_endpoint,
        access_key=settings.storage_access_key.get_secret_value(),
        secret_key=settings.storage_secret_key.get_secret_value(),
        secure=settings.storage_secure,
        http_client=PoolManager(timeout=Timeout(connect=2, read=3), retries=0),
    )
    return client.bucket_exists(settings.storage_bucket)


@router.get("/health/live")
def live():
    return {"data": {"status": "alive"}}


@router.get("/health/ready")
def ready(request: Request, db: Session = Depends(get_db)):
    checks = {"database": False, "schema": False, "storage": False}
    try:
        checks["database"] = db.scalar(text("SELECT 1")) == 1
        checks["schema"] = frozenset(
            db.scalars(text("SELECT version_num FROM public.alembic_version"))
        ) == migration_heads()
    except Exception:
        db.rollback()
    try:
        checks["storage"] = check_storage()
    except Exception:
        pass
    if all(checks.values()):
        return {"data": {"status": "ready", "checks": checks}}
    return JSONResponse(
        status_code=503,
        content={
            "error": {
                "code": "NOT_READY",
                "message": "Dịch vụ phụ thuộc chưa sẵn sàng",
                "details": checks,
                "request_id": request.state.request_id,
            }
        },
    )
