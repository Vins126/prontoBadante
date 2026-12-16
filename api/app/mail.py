"""Minimal email sender (Mailpit in development, any SMTP in production)."""

import smtplib
from email.message import EmailMessage

from app.config import get_settings


class MailError(Exception):
    """The email was not sent. The message never contains the recipient or the content."""


def send_email(to: str, subject: str, body_text: str) -> None:
    settings = get_settings()
    msg = EmailMessage()
    msg["From"] = settings.mail_from
    msg["To"] = to
    msg["Subject"] = subject
    msg.set_content(body_text)
    try:
        with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=10) as smtp:
            smtp.send_message(msg)
    except (OSError, smtplib.SMTPException, ValueError) as exc:
        # SMTP errors quote the recipient and callers log them with the traceback.
        raise MailError(f"email not sent: {type(exc).__name__}") from None
