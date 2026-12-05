import smtplib
import ssl
from email.headerregistry import Address
from email.message import EmailMessage

from starlette.concurrency import run_in_threadpool

from app.core.config import settings
from app.core.exceptions import DeliveryUnavailable


def _deliver(message: EmailMessage):
    with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=8) as server:
        if settings.smtp_use_tls:
            server.starttls(context=ssl.create_default_context())
        if settings.smtp_username:
            server.login(settings.smtp_username, settings.smtp_password.get_secret_value())
        server.send_message(message)


async def send(to: str, subject: str, body: str):
    message = EmailMessage()
    message["From"] = Address(settings.smtp_from_name, addr_spec=str(settings.smtp_from_email))
    message["To"] = to
    message["Subject"] = subject
    message.set_content(body)
    try:
        await run_in_threadpool(_deliver, message)
    except (OSError, smtplib.SMTPException) as exc:
        raise DeliveryUnavailable() from exc
