import logging

from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from starlette.exceptions import HTTPException

logger = logging.getLogger("datn.errors")


class DomainError(Exception):
    def __init__(self, status: int, code: str, message: str, details: dict | None = None):
        self.status = status
        self.code = code
        self.message = message
        self.details = details or {}


def error_response(request: Request, status: int, code: str, message: str, details=None):
    request_id = getattr(request.state, "request_id", "")
    return JSONResponse(
        status_code=status,
        content={
            "error": {
                "code": code,
                "message": message,
                "details": jsonable_encoder(details or {}),
                "request_id": request_id,
            }
        },
        headers={"X-Request-ID": request_id},
    )


def install_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(DomainError)
    async def domain_error(request: Request, exc: DomainError):
        return error_response(request, exc.status, exc.code, exc.message, exc.details)

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, exc: RequestValidationError):
        # Do not echo input (password/token/PII) in validation errors.
        issues = [
            {"loc": list(e["loc"]), "type": e["type"], "message": e["msg"]} for e in exc.errors()
        ]
        return error_response(
            request, 422, "VALIDATION_ERROR", "Dữ liệu không hợp lệ", {"issues": issues}
        )

    @app.exception_handler(HTTPException)
    async def http_error(request: Request, exc: HTTPException):
        codes = {
            401: "UNAUTHORIZED",
            403: "FORBIDDEN",
            404: "NOT_FOUND",
            409: "CONFLICT",
            429: "RATE_LIMITED",
        }
        return error_response(
            request, exc.status_code, codes.get(exc.status_code, "HTTP_ERROR"), str(exc.detail)
        )

    @app.exception_handler(IntegrityError)
    async def integrity_error(request: Request, exc: IntegrityError):
        # The DB detail can contain personal data and must not be returned or logged.
        return error_response(
            request, 409, "DATA_CONFLICT", "Dữ liệu hoặc trạng thái vi phạm ràng buộc"
        )

    @app.exception_handler(SQLAlchemyError)
    async def database_error(request: Request, exc: SQLAlchemyError):
        logger.error(
            "database_error request_id=%s type=%s", request.state.request_id, type(exc).__name__
        )
        return error_response(request, 503, "DATABASE_UNAVAILABLE", "Cơ sở dữ liệu chưa sẵn sàng")

    @app.exception_handler(Exception)
    async def unexpected_error(request: Request, exc: Exception):
        logger.error(
            "unexpected_error request_id=%s type=%s", request.state.request_id, type(exc).__name__
        )
        return error_response(request, 500, "INTERNAL_ERROR", "Lỗi hệ thống")
