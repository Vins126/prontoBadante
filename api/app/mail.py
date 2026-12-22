"""Minimal email sender (Mailpit in development, any SMTP in production)."""

import smtplib
import ssl
from email.message import EmailMessage

from app.config import Settings, get_settings


class MailError(Exception):
    """The email was not sent. The message never contains the recipient or the content."""


def _connect(settings: Settings) -> smtplib.SMTP:
    host, port = settings.smtp_host, settings.smtp_port
    if settings.smtp_tls == "ssl":
        return smtplib.SMTP_SSL(host, port, timeout=10, context=ssl.create_default_context())
    smtp = smtplib.SMTP(host, port, timeout=10)
    if settings.smtp_tls == "starttls":
        try:
            smtp.starttls(context=ssl.create_default_context())
        except BaseException:
            smtp.close()
            raise
    return smtp


def send_email(to: str, subject: str, body_text: str) -> None:
    settings = get_settings()
    msg = EmailMessage()
    msg["From"] = settings.mail_from
    msg["To"] = to
    msg["Subject"] = subject
    if settings.mail_reply_to:
        msg["Reply-To"] = settings.mail_reply_to
    msg.set_content(body_text)
    try:
        with _connect(settings) as smtp:
            if settings.smtp_user:
                smtp.login(settings.smtp_user, settings.smtp_password.get_secret_value())
            smtp.send_message(msg)
    except (OSError, smtplib.SMTPException, ValueError) as exc:
        # SMTP errors quote the recipient and callers log them with the traceback.
        raise MailError(f"email not sent: {type(exc).__name__}") from None
