# ruff: noqa: F401, F811 - the fixtures imported below are also arguments
"""The file of a qualification: checked, scanned, encrypted, hers alone (#111)."""

import os
import re
import socketserver
import struct
import threading
import uuid
from collections.abc import Iterator
from datetime import date
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.caregivers.documents import MAX_BYTES, content_type_of, is_infected
from app.config import get_settings
from app.models import AuditLog, Caregiver, Qualification, QualificationDocument
from app.personal_data.export import export_caregiver
from app.retention import erase_caregiver
from app.routers import caregivers as caregivers_router
from tests.test_caregiver_application import (
    authenticate_as,
    clear_application_limiter,
    clear_dependency_overrides,
    engine,
    payload,
    session,
)
from tests.test_caregiver_profile import _staff, client, me

PDF = b"%PDF-1.4\n1 0 obj << /Type /Catalog >> endobj\ntrailer << >>\n%%EOF\n"
PNG = b"\x89PNG\r\n\x1a\n\0\0\0\rIHDR" + b"\0" * 17 + b"\0\0\0\0IEND\xaeB`\x82"
JPEG = b"\xff\xd8\xff\xe0\0\x10JFIF\0" + b"\0" * 40 + b"\xff\xd9"
# The harmless string every antivirus reports. Split, so that this file is not reported too.
EICAR = rb"X5O!P%@AP[4\PZX54(P^)7CC)7}$" + b"EICAR-STANDARD-ANTIVIRUS-TEST-FILE!$H+H*"


class _Clamd(socketserver.BaseRequestHandler):
    """Speaks INSTREAM like clamd, and knows one virus."""

    def handle(self) -> None:
        stream = self.request.makefile("rb")
        assert stream.read(10) == b"zINSTREAM\0"
        content = b""
        while size := struct.unpack("!I", stream.read(4))[0]:
            content += stream.read(size)
        if b"BREAK-THE-SCANNER" in content:
            answer = b"INSTREAM size limit exceeded. ERROR\0"
        elif b"EICAR-STANDARD" in content:
            answer = b"stream: Eicar-Signature FOUND\0"
        else:
            answer = b"stream: OK\0"
        self.request.sendall(answer)


@pytest.fixture
def scanner(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    caregivers_router.document_limiter.clear()
    with socketserver.ThreadingTCPServer(("127.0.0.1", 0), _Clamd) as server:
        threading.Thread(target=server.serve_forever, daemon=True).start()
        monkeypatch.setattr(
            get_settings(), "document_scanner", f"127.0.0.1:{server.server_address[1]}"
        )
        yield
        server.shutdown()


@pytest.fixture
def mine(me: Caregiver, session: Session) -> str:
    qualification = session.scalar(select(Qualification).where(Qualification.caregiver_id == me.id))
    assert qualification is not None
    return f"/caregivers/me/qualifications/{qualification.id}/document"


def _send(client: TestClient, path: str, content: bytes, kind: str = "application/pdf"):
    return client.put(path, content=content, headers={"Content-Type": kind})


@pytest.mark.parametrize(
    ("content", "expected"),
    [
        (PDF, "application/pdf"),
        (PNG, "image/png"),
        (JPEG, "image/jpeg"),
        (b"MZ\x90\0" + PDF, None),
        (b"<html><script>alert(1)</script></html>", None),
        (b"%PDF-1.4 cut in half", None),
        (b"GIF89a", None),
        (b"", None),
    ],
)
def test_the_bytes_say_what_the_file_is(content: bytes, expected: str | None) -> None:
    assert content_type_of(content) == expected


@pytest.mark.skipif("CLAMAV_TEST" not in os.environ, reason="CLAMAV_TEST=host:port not set")
def test_a_real_clamav_finds_the_test_virus(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings(), "document_scanner", os.environ["CLAMAV_TEST"])
    assert is_infected(EICAR)
    assert not is_infected(PDF + b"\0" * (MAX_BYTES - len(PDF)))


def test_no_matching_or_prompt_code_reads_the_files() -> None:
    root = Path(caregivers_router.__file__).parents[1]
    for folder in ("matching", "llm"):
        for source in (root / folder).rglob("*.py"):
            assert not re.search(r"QualificationDocument|caregivers\.documents", source.read_text())


@pytest.mark.db
def test_send_open_replace_and_remove(
    client: TestClient, session: Session, mine: str, scanner: None
) -> None:
    sent = _send(client, mine, PDF, "image/png")  # what the browser says does not count
    assert sent.status_code == 200, sent.text
    assert sent.json()["document"]["content_type"] == "application/pdf"
    assert sent.json()["document"]["size_bytes"] == len(PDF)

    opened = client.get(mine)
    assert opened.content == PDF
    assert opened.headers["content-type"] == "application/pdf"
    assert opened.headers["x-content-type-options"] == "nosniff"
    assert opened.headers["cache-control"] == "private, no-store"

    assert _send(client, mine, JPEG).status_code == 200
    assert client.get(mine).content == JPEG
    assert session.scalar(select(func.count()).select_from(QualificationDocument)) == 1

    assert client.delete(mine).status_code == 204
    assert client.get(mine).status_code == 404
    assert client.delete(mine).status_code == 404
    assert client.get("/caregivers/me").json()["qualifications"][0]["document"] is None


@pytest.mark.db
def test_the_database_holds_only_encrypted_bytes(
    client: TestClient, session: Session, mine: str, scanner: None
) -> None:
    marked = PDF.replace(b"/Catalog", b"/Catalog MARIO-ROSSI")
    assert _send(client, mine, marked).status_code == 200
    stored = session.scalar(text("select content_encrypted from qualification_documents"))
    assert stored is not None
    assert b"MARIO-ROSSI" not in bytes(stored)
    assert b"%PDF" not in bytes(stored)

    # The bytes moved to another row do not open.
    session.execute(text("update qualification_documents set id = gen_random_uuid()"))
    session.commit()
    assert client.get(mine).status_code == 409


@pytest.mark.db
def test_disguised_oversized_and_infected_files_are_refused(
    client: TestClient, session: Session, mine: str, scanner: None
) -> None:
    disguised = _send(client, mine, b"MZ\x90\0 a program called diploma.pdf")
    assert disguised.status_code == 422
    assert disguised.json()["detail"] == "document must be a PDF, JPEG or PNG file"

    assert _send(client, mine, PDF + b"\0" * MAX_BYTES).status_code == 413

    infected = _send(client, mine, PDF.replace(b"%%EOF", EICAR + b"\n%%EOF"))
    assert infected.status_code == 422
    assert infected.json()["detail"] == "document refused by the virus scanner"

    assert session.scalar(select(func.count()).select_from(QualificationDocument)) == 0
    actions = session.scalars(select(AuditLog.action)).all()
    assert actions.count("qualification.document_refused") == 1
    assert "qualification.document_added" not in actions


@pytest.mark.db
def test_the_largest_file_allowed_is_kept_whole(
    client: TestClient, mine: str, scanner: None
) -> None:
    largest = PDF[:-6] + b"\0" * (MAX_BYTES - len(PDF)) + b"%%EOF\n"
    assert len(largest) == MAX_BYTES
    assert _send(client, mine, largest).status_code == 200
    assert client.get(mine).content == largest


@pytest.mark.db
@pytest.mark.parametrize("address", ["", "127.0.0.1:1", "not an address"])
def test_without_a_scanner_nothing_is_kept(
    client: TestClient,
    session: Session,
    mine: str,
    monkeypatch: pytest.MonkeyPatch,
    address: str,
) -> None:
    monkeypatch.setattr(get_settings(), "document_scanner", address)
    assert _send(client, mine, PDF).status_code == 503
    assert session.scalar(select(func.count()).select_from(QualificationDocument)) == 0
    offered = client.get("/caregivers/me").json()["qualifications"][0]["accepts_document"]
    assert offered is bool(address)


@pytest.mark.db
def test_a_scanner_in_trouble_is_not_a_yes(client: TestClient, mine: str, scanner: None) -> None:
    broken = PDF.replace(b"/Catalog", b"/BREAK-THE-SCANNER")
    assert _send(client, mine, broken).status_code == 503


@pytest.mark.db
def test_a_caregiver_reaches_only_her_own(
    client: TestClient, session: Session, me: Caregiver, mine: str, scanner: None
) -> None:
    assert _send(client, mine, PDF).status_code == 200
    qualification_id = mine.split("/")[4]
    other = payload(1)
    assert client.post("/caregivers/applications", json=other).status_code == 201
    authenticate_as(session, other["email"].lower())

    assert client.get(mine).status_code == 404
    assert _send(client, mine, JPEG).status_code == 404
    assert client.delete(mine).status_code == 404
    staff_path = f"/caregivers/{me.id}/qualifications/{qualification_id}/document"
    assert client.get(staff_path).status_code == 403


@pytest.mark.db
def test_each_opening_by_the_staff_is_in_the_audit_log(
    client: TestClient, session: Session, me: Caregiver, mine: str, scanner: None
) -> None:
    assert _send(client, mine, PNG).status_code == 200
    qualification_id = mine.split("/")[4]
    operator = _staff(session)
    path = f"/caregivers/{me.id}/qualifications/{qualification_id}/document"
    for _ in range(2):
        opened = client.get(path)
        assert opened.status_code == 200
        assert opened.content == PNG
    assert client.get(path.replace(str(me.id), str(uuid.uuid4()))).status_code == 404
    rows = session.scalars(
        select(AuditLog).where(AuditLog.action == "qualification.document_viewed")
    ).all()
    assert [(r.actor_user_id, r.entity_id) for r in rows] == [(operator.id, qualification_id)] * 2


@pytest.mark.db
def test_after_the_verification_the_file_cannot_change(
    client: TestClient, session: Session, me: Caregiver, mine: str, scanner: None
) -> None:
    assert _send(client, mine, PDF).status_code == 200
    qualification_id = mine.split("/")[4]
    _staff(session)
    verify = f"/caregivers/{me.id}/qualifications/{qualification_id}/verify"
    assert client.post(verify).json()["accepts_document"] is False
    authenticate_as(session, payload(0)["email"].lower())
    assert _send(client, mine, PNG).status_code == 409
    assert client.delete(mine).status_code == 409
    assert client.get(mine).content == PDF


@pytest.mark.db
def test_erasing_the_caregiver_or_the_qualification_erases_the_file(
    client: TestClient, session: Session, me: Caregiver, mine: str, scanner: None
) -> None:
    count = select(func.count()).select_from(QualificationDocument)
    assert _send(client, mine, PDF).status_code == 200
    caregiver_id = me.id
    assert client.delete(mine.removesuffix("/document")).status_code == 204
    assert session.scalar(count) == 0

    body = {"type": "oss", "issuer": "Ente", "issued_on": str(date(2020, 1, 1))}
    added = client.post("/caregivers/me/qualifications", json=body).json()
    assert added["document"] is None
    path = f"/caregivers/me/qualifications/{added['id']}/document"
    assert _send(client, path, PDF).status_code == 200
    session.expire_all()
    copy = export_caregiver(session, caregiver_id)
    assert copy is not None
    assert [f.path for f in copy.files] == [
        f"/caregivers/{caregiver_id}/qualifications/{added['id']}/document"
    ]
    assert copy.data["qualification_documents"][0]["size_bytes"] == len(PDF)
    assert "DOCUMENTI DELLE QUALIFICHE" in copy.summary
    assert erase_caregiver(session, caregiver_id)
    session.commit()
    assert session.scalar(count) == 0
