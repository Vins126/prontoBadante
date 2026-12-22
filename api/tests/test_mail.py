"""Email errors must not carry personal data: callers log them with the traceback."""

import base64
import contextlib
import logging
import smtplib
import socket
import ssl
import threading
from datetime import UTC, datetime, timedelta

import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID

from app import mail
from app.config import Settings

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


class SmtpServer:
    """A tiny real SMTP server on a local port that records the session."""

    def __init__(self, tls: str, cert: tuple[str, str]) -> None:
        self.context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        self.context.load_cert_chain(*cert)
        self.tls = tls
        self.commands: list[tuple[str, bool]] = []  # (line, sent over TLS)
        self.socket = socket.create_server(("127.0.0.1", 0))
        self.port = self.socket.getsockname()[1]
        self.thread = threading.Thread(target=self._serve, daemon=True)
        self.thread.start()

    def _serve(self) -> None:
        conn, _ = self.socket.accept()
        conn.settimeout(5)
        secure = self.tls == "ssl"
        with contextlib.suppress(OSError):
            if secure:
                conn = self.context.wrap_socket(conn, server_side=True)
            conn.sendall(b"220 test\r\n")
            stream = conn.makefile("rb")
            while line := stream.readline().decode().rstrip("\r\n"):
                self.commands.append((line, secure))
                verb = line.split()[0].upper()
                if verb == "EHLO":
                    conn.sendall(b"250-test\r\n250-STARTTLS\r\n250 AUTH PLAIN\r\n")
                elif verb == "STARTTLS":
                    conn.sendall(b"220 go\r\n")
                    conn = self.context.wrap_socket(conn, server_side=True)
                    stream = conn.makefile("rb")
                    secure = True
                elif verb == "AUTH":
                    conn.sendall(b"235 ok\r\n")
                elif verb == "DATA":
                    conn.sendall(b"354 go\r\n")
                    while (body := stream.readline().decode().rstrip("\r\n")) != ".":
                        self.commands.append((body or " ", secure))
                    conn.sendall(b"250 ok\r\n")
                elif verb == "QUIT":
                    conn.sendall(b"221 bye\r\n")
                    break
                else:
                    conn.sendall(b"250 ok\r\n")
        conn.close()


@pytest.fixture(scope="module")
def certificate(tmp_path_factory) -> tuple[str, str]:
    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "localhost")])
    now = datetime.now(UTC)
    cert = (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(name)
        .public_key(key.public_key())
        .serial_number(1)
        .not_valid_before(now - timedelta(days=1))
        .not_valid_after(now + timedelta(days=1))
        .add_extension(x509.SubjectAlternativeName([x509.DNSName("localhost")]), critical=False)
        .add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True)
        .sign(key, hashes.SHA256())
    )
    folder = tmp_path_factory.mktemp("smtp")
    cert_file, key_file = folder / "cert.pem", folder / "key.pem"
    cert_file.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    key_file.write_bytes(
        key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        )
    )
    return str(cert_file), str(key_file)


def _settings(server: SmtpServer) -> Settings:
    return Settings(
        smtp_host="localhost",
        smtp_port=server.port,
        smtp_tls=server.tls,
        smtp_user="utente",
        smtp_password="una-password",
        mail_reply_to="servizio@example.org",
    )


@pytest.mark.parametrize("tls", ["starttls", "ssl"])
def test_real_server_gets_login_and_message_only_over_tls(monkeypatch, certificate, tls) -> None:
    server = SmtpServer(tls, certificate)
    monkeypatch.setattr(mail, "get_settings", lambda: _settings(server))
    trusted = ssl.create_default_context(cafile=certificate[0])
    monkeypatch.setattr(mail.ssl, "create_default_context", lambda: trusted)
    mail.send_email(RECIPIENT, "Oggetto", BODY)
    server.thread.join(5)
    sent = dict(server.commands)
    login = base64.b64encode(b"\0utente\0una-password").decode()
    assert sent[f"AUTH PLAIN {login}"] and sent[BODY]
    assert sent["Reply-To: servizio@example.org"]


@pytest.mark.parametrize("tls", ["starttls", "ssl"])
def test_untrusted_certificate_stops_before_the_login(monkeypatch, certificate, tls) -> None:
    server = SmtpServer(tls, certificate)
    monkeypatch.setattr(mail, "get_settings", lambda: _settings(server))
    with pytest.raises(mail.MailError, match="SSLCertVerificationError"):
        mail.send_email(RECIPIENT, "Oggetto", BODY)
    server.thread.join(5)
    assert not any(line.startswith(("AUTH", "MAIL")) for line, _ in server.commands)
