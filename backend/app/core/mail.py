import smtplib
import ssl
from email.message import EmailMessage

from app.core.config import get_settings
from app.core.exceptions import DomainError


def send_action_email(recipient: str, subject: str, link: str, details: str | None = None):
    settings = get_settings()
    message = EmailMessage()
    message["From"] = settings.smtp_from
    message["To"] = recipient
    message["Subject"] = subject
    extra = f"\n\n{details.strip()}" if details and details.strip() else ""
    message.set_content(
        f"{subject}{extra}\n\nMở liên kết sau để tiếp tục:\n{link}\n\nNếu bạn không yêu cầu, hãy bỏ qua email này."
    )
    security = settings.smtp_security.upper()
    if security not in {"NONE", "STARTTLS", "SSL"}:
        raise DomainError(503, "SMTP_CONFIGURATION", "Cấu hình gửi thư không hợp lệ")
    try:
        factory = smtplib.SMTP_SSL if security == "SSL" else smtplib.SMTP
        kwargs = {"context": ssl.create_default_context()} if security == "SSL" else {}
        with factory(settings.smtp_host, settings.smtp_port, timeout=5, **kwargs) as smtp:
            if security == "STARTTLS":
                smtp.starttls(context=ssl.create_default_context())
            if settings.smtp_username:
                smtp.login(settings.smtp_username, settings.smtp_password.get_secret_value())
            refused = smtp.send_message(message)
            if refused:
                raise smtplib.SMTPRecipientsRefused(refused)
    except (OSError, smtplib.SMTPException) as exc:
        raise DomainError(
            503, "SMTP_UNAVAILABLE", "Dịch vụ gửi thư chưa sẵn sàng; không xác nhận đã gửi"
        ) from exc
