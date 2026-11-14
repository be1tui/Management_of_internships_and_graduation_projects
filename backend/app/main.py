import logging

from fastapi import FastAPI

from app.core.exceptions import install_exception_handlers
from app.core.logging import RequestLoggingMiddleware
from app.modules.health.router import router as health_router


def create_app():
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s %(message)s")
    app = FastAPI(title="DATN API", version="0.1.0", docs_url="/docs", redoc_url=None)
    app.add_middleware(RequestLoggingMiddleware)
    install_exception_handlers(app)
    app.include_router(health_router)
    return app


app = create_app()
