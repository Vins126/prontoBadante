"""Email errors must not carry personal data: callers log them with the traceback."""

import logging
import smtplib

import pytest

from app import mail

RECIPIENT = "famiglia.sintetica@example.org"
BODY = "Testo riservato"


@pytest.mark.parametrize(
    "error",
    [
        smtplib.SMTPRecipientsRefused({RECIPIENT: (550, b"no such user")}),
        smtplib.SMTPDataError(550, f"rejected {RECIPIENT}".encode()),
        ConnectionRefusedError("refused"),
    ],
)
def test_failed_email_never_logs_the_recipient(monkeypatch, caplog, error) -> None:
    class BrokenSmtp:
        def __init__(self, *args: object, **kwargs: object) -> None: ...
        def __enter__(self) -> "BrokenSmtp":
            return self

        def __exit__(self, *args: object) -> None: ...
        def send_message(self, msg: object) -> None:
            raise error

    monkeypatch.setattr(mail.smtplib, "SMTP", BrokenSmtp)
    with pytest.raises(mail.MailError) as caught:
        mail.send_email(RECIPIENT, "Oggetto", BODY)
    logging.getLogger("test").error("could not send", exc_info=caught.value)
    assert type(error).__name__ in caplog.text
    assert RECIPIENT not in caplog.text and BODY not in caplog.text
