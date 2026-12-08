import logging

from fastapi import FastAPI

from app.core.exceptions import install_exception_handlers
from app.core.logging import RequestLoggingMiddleware
from app.modules.academic.account_router import router as academic_accounts_router
from app.modules.academic.router import router as academic_router
from app.modules.admin.router import router as admin_router
from app.modules.ai.router import router as ai_router
from app.modules.auth.router import router as auth_router
from app.modules.dashboard.router import router as dashboard_router
from app.modules.defenses.router import router as defense_router
from app.modules.files.cv_router import router as cv_router
from app.modules.files.router import router as files_router
from app.modules.grades.router import router as grades_router
from app.modules.health.router import router as health_router
from app.modules.internships.application_router import router as application_router
from app.modules.internships.partnership_router import (
    alias_router as partnership_alias_router,
)
from app.modules.internships.partnership_router import router as partnership_router
from app.modules.internships.placement_router import router as placement_router
from app.modules.internships.posting_router import router as posting_router
from app.modules.internships.router import router as internships_router
from app.modules.notifications.router import router as notifications_router
from app.modules.reports.router import router as reports_router
from app.modules.theses.router import router as theses_router


def create_app():
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s %(message)s")
    app = FastAPI(title="DATN API", version="0.1.0", docs_url="/docs", redoc_url=None)
    app.add_middleware(RequestLoggingMiddleware)
    install_exception_handlers(app)
    app.include_router(health_router)
    app.include_router(files_router)
    app.include_router(cv_router)
    app.include_router(internships_router)
    app.include_router(placement_router)
    app.include_router(partnership_router)
    app.include_router(partnership_alias_router)
    app.include_router(posting_router)
    app.include_router(application_router)
    app.include_router(auth_router)
    app.include_router(admin_router)
    app.include_router(notifications_router)
    app.include_router(grades_router)
    app.include_router(academic_router)
    app.include_router(academic_accounts_router)
    app.include_router(theses_router)
    app.include_router(ai_router)
    app.include_router(defense_router)
    app.include_router(dashboard_router)
    app.include_router(reports_router)
    return app


app = create_app()
