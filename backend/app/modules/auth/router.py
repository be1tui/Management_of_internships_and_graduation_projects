from uuid import UUID

from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import DomainError
from app.core.permissions import Principal, require_principal
from app.db.session import get_db
from app.modules.auth import repository, schemas, service

router = APIRouter(prefix="/api/v1", tags=["auth"])
REFRESH_COOKIE = "datn_refresh"
COOKIE_PATH = "/api/v1/auth"


def require_same_origin(request: Request):
    # Required custom header forces same-origin fetch or a successful CORS preflight.
    # No CORS middleware permits third-party origins. Origin must match when present.
    if (
        request.headers.get("X-DATN-CSRF") != "1"
        or (
            request.headers.get("origin") is not None
            and request.headers["origin"] != get_settings().web_origin
        )
        or request.headers.get("sec-fetch-site") == "cross-site"
    ):
        raise DomainError(403, "CSRF_REJECTED", "Yêu cầu xác thực không hợp lệ")


def client_address(request: Request):
    import ipaddress

    value = request.client.host if request.client else "127.0.0.1"
    try:
        return str(ipaddress.ip_address(value))
    except ValueError:
        return "127.0.0.1"


def set_refresh_cookie(response: Response, token, expires):
    from datetime import UTC

    from app.core.security import now

    response.set_cookie(
        REFRESH_COOKIE,
        token,
        max_age=max(0, int((expires - now()).total_seconds())),
        expires=expires.astimezone(UTC),
        httponly=True,
        secure=get_settings().cookie_secure,
        samesite="strict",
        path=COOKIE_PATH,
    )


def clear_refresh_cookie(response: Response):
    response.delete_cookie(
        REFRESH_COOKIE,
        path=COOKIE_PATH,
        httponly=True,
        secure=get_settings().cookie_secure,
        samesite="strict",
    )


@router.post(
    "/auth/login",
    response_model=schemas.Envelope[schemas.TokenRead],
    dependencies=[Depends(require_same_origin)],
)
def login(
    payload: schemas.Login, request: Request, response: Response, db: Session = Depends(get_db)
):
    result, token, expires = service.login(
        db,
        payload.identifier,
        payload.password,
        client_address(request),
        request.headers.get("user-agent"),
    )
    set_refresh_cookie(response, token, expires)
    return {"data": result}


@router.post(
    "/auth/refresh",
    response_model=schemas.Envelope[schemas.TokenRead],
    dependencies=[Depends(require_same_origin)],
)
def refresh(request: Request, response: Response, db: Session = Depends(get_db)):
    result, token, expires = service.refresh(
        db,
        request.cookies.get(REFRESH_COOKIE),
        client_address(request),
        request.headers.get("user-agent"),
    )
    set_refresh_cookie(response, token, expires)
    return {"data": result}


@router.post("/auth/logout")
def logout(
    response: Response,
    principal: Principal = Depends(require_principal),
    db: Session = Depends(get_db),
):
    service.logout(db, principal)
    clear_refresh_cookie(response)
    return {"data": {"logged_out": True}}


@router.post("/auth/logout-all")
def logout_all(
    response: Response,
    principal: Principal = Depends(require_principal),
    db: Session = Depends(get_db),
):
    service.logout(db, principal, all_sessions=True)
    clear_refresh_cookie(response)
    return {"data": {"logged_out": True}}


@router.post("/auth/forgot-password", status_code=202, dependencies=[Depends(require_same_origin)])
def forgot_password(
    payload: schemas.ForgotPassword, request: Request, db: Session = Depends(get_db)
):
    service.forgot_password(db, payload.identifier, client_address(request))
    return {
        "data": {
            "message": "Nếu tài khoản hợp lệ và dịch vụ thư sẵn sàng, hướng dẫn sẽ được gửi đến email đã xác minh."
        }
    }


@router.post("/auth/reset-password", dependencies=[Depends(require_same_origin)])
def reset_password(
    payload: schemas.ResetPassword, response: Response, db: Session = Depends(get_db)
):
    service.consume_password_token(db, payload.token, payload.new_password, "RESET_PASSWORD")
    clear_refresh_cookie(response)
    return {"data": {"message": "Đã đặt lại mật khẩu; vui lòng đăng nhập lại."}}


@router.post("/auth/accept-invitation", dependencies=[Depends(require_same_origin)])
def accept_invitation(payload: schemas.AcceptInvitation, db: Session = Depends(get_db)):
    service.consume_password_token(db, payload.token, payload.new_password, "ACCOUNT_INVITE")
    return {"data": {"activated": True, "message": "Tài khoản đã được kích hoạt."}}


@router.get("/me", response_model=schemas.Envelope[schemas.MeRead])
def me(principal: Principal = Depends(require_principal), db: Session = Depends(get_db)):
    return {"data": repository.me_read(db, principal.user_id)}


@router.patch("/me", response_model=schemas.Envelope[schemas.MeRead])
def update_me(
    payload: schemas.ProfileUpdate,
    principal: Principal = Depends(require_principal),
    db: Session = Depends(get_db),
):
    return {"data": service.update_profile(db, principal, payload)}


@router.get("/me/settings", response_model=schemas.Envelope[schemas.SettingsRead])
def settings(principal: Principal = Depends(require_principal), db: Session = Depends(get_db)):
    return {"data": repository.settings_read(db, principal.user_id)}


@router.patch("/me/settings", response_model=schemas.Envelope[schemas.SettingsRead])
def update_settings(
    payload: schemas.SettingsUpdate,
    principal: Principal = Depends(require_principal),
    db: Session = Depends(get_db),
):
    return {"data": service.update_settings(db, principal, payload)}


@router.post("/me/change-password")
def change_password(
    payload: schemas.ChangePassword,
    response: Response,
    principal: Principal = Depends(require_principal),
    db: Session = Depends(get_db),
):
    service.change_password(db, principal, payload)
    clear_refresh_cookie(response)
    return {"data": {"message": "Đã đổi mật khẩu và thu hồi mọi phiên; vui lòng đăng nhập lại."}}


@router.get("/me/sessions", response_model=schemas.Envelope[list[schemas.SessionRead]])
def sessions(principal: Principal = Depends(require_principal), db: Session = Depends(get_db)):
    return {"data": service.list_sessions(db, principal)}


@router.post("/me/request-email-change")
def request_email_change(
    payload: schemas.EmailChange,
    principal: Principal = Depends(require_principal),
    db: Session = Depends(get_db),
):
    service.request_email_change(db, principal, payload.new_email)
    return {"data": {"message": "SMTP đã nhận thư xác minh email mới và cảnh báo cho email cũ."}}


@router.post("/auth/confirm-email-change", dependencies=[Depends(require_same_origin)])
def confirm_email_change(
    payload: schemas.ConfirmEmailChange, response: Response, db: Session = Depends(get_db)
):
    service.confirm_email_change(db, payload.token)
    clear_refresh_cookie(response)
    return {"data": {"message": "Đã xác minh email mới; vui lòng đăng nhập lại."}}


@router.delete("/me/sessions/{session_id}")
def revoke_session(
    session_id: UUID,
    response: Response,
    principal: Principal = Depends(require_principal),
    db: Session = Depends(get_db),
):
    service.revoke_session(db, principal, session_id)
    if session_id == principal.session_id:
        clear_refresh_cookie(response)
    return {"data": {"revoked": True}}
