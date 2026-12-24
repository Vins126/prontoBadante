"""The file of a qualification: checked, scanned by our own ClamAV and kept encrypted.

It lives in the database, never on disk: the encrypted backups, the restore and the erasure of a
caregiver cover it with nothing to add. No prompt and no matching code reads it.
"""

import hmac
import os
import re
import socket
import struct
import uuid
from datetime import UTC, datetime

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from fastapi import Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.audit import audit
from app.caregivers.service import (
    CaregiverConflictError,
    CaregiverNotFoundError,
    CaregiverValidationError,
    qualification_out,
)
from app.config import get_settings
from app.models import Caregiver, Qualification, QualificationDocument, User
from app.schemas.caregivers import QualificationOut

MAX_BYTES = 10 * 1024 * 1024
_NONCE = 12
_TIMEOUT_S = 30.0
_CHUNK = 64 * 1024
_PNG = b"\x89PNG\r\n\x1a\n"


class ScannerUnavailableError(Exception):
    """Without a scan a file is never accepted."""


def content_type_of(content: bytes) -> str | None:
    """What the bytes are, whatever the name or the browser says. None: not accepted."""
    if content.startswith(b"%PDF-") and b"%%EOF" in content[-2048:]:
        return "application/pdf"
    if content.startswith(b"\xff\xd8\xff") and b"\xff\xd9" in content[-2048:]:
        return "image/jpeg"
    if content.startswith(_PNG) and content[12:16] == b"IHDR" and b"IEND" in content[-2048:]:
        return "image/png"
    return None


def is_infected(content: bytes) -> bool:
    """Asks clamd over TCP (INSTREAM). Any answer that is not a clear yes or no is a failure."""
    match = re.fullmatch(r"(.+):(\d+)", get_settings().document_scanner)
    if match is None:
        raise ScannerUnavailableError("no scanner")
    try:
        with socket.create_connection((match[1], int(match[2])), timeout=_TIMEOUT_S) as clamd:
            clamd.sendall(b"zINSTREAM\0")
            for start in range(0, len(content), _CHUNK):
                part = content[start : start + _CHUNK]
                clamd.sendall(struct.pack("!I", len(part)) + part)
            clamd.sendall(struct.pack("!I", 0))
            answer = b""
            while not answer.endswith(b"\0") and (more := clamd.recv(4096)):
                answer += more
    except OSError as exc:
        raise ScannerUnavailableError("scanner does not answer") from exc
    if answer == b"stream: OK\0":
        return False
    if answer.endswith(b" FOUND\0"):
        return True
    raise ScannerUnavailableError("scanner answered with an error")


def _cipher() -> AESGCM:
    key = get_settings().secret_key.get_secret_value().encode()
    return AESGCM(hmac.digest(key, b"qualification-document:v1", "sha256"))


def _encrypt(document_id: uuid.UUID, content: bytes) -> bytes:
    nonce = os.urandom(_NONCE)
    # Bound to its row: the bytes of one document cannot be passed off as another.
    return nonce + _cipher().encrypt(nonce, content, document_id.bytes)


def _decrypt(document: QualificationDocument) -> bytes:
    stored = document.content_encrypted
    return _cipher().decrypt(stored[:_NONCE], stored[_NONCE:], document.id.bytes)


def _own_open(session: Session, user: User, qualification_id: uuid.UUID) -> Qualification:
    """Hers, locked, and not yet verified: what the operator approved does not change later."""
    qualification = session.scalar(
        select(Qualification)
        .join(Caregiver, Caregiver.id == Qualification.caregiver_id)
        .where(Qualification.id == qualification_id, Caregiver.user_id == user.id)
        .with_for_update(of=Qualification)
        .execution_options(populate_existing=True)
    )
    if qualification is None:
        raise CaregiverNotFoundError("qualification not found")
    if qualification.verified_at is not None:
        raise CaregiverConflictError("the document of a verified qualification cannot change")
    return qualification


def save_document(
    session: Session,
    user: User,
    qualification_id: uuid.UUID,
    content: bytes,
    request: Request | None = None,
) -> QualificationOut:
    """One file for each qualification: a new one takes the place of the old one."""
    content_type = content_type_of(content)
    if content_type is None:
        raise CaregiverValidationError("document must be a PDF, JPEG or PNG file")
    _own_open(session, user, qualification_id)
    session.commit()  # no lock while the scanner works
    if is_infected(content):
        audit(
            session,
            user,
            "qualification.document_refused",
            "qualification",
            str(qualification_id),
            request,
        )
        session.commit()
        raise CaregiverValidationError("document refused by the virus scanner")

    qualification = _own_open(session, user, qualification_id)
    if qualification.document is not None:
        session.delete(qualification.document)
        session.flush()
        session.expire(qualification, ["document"])
    document_id = uuid.uuid4()
    qualification.document = QualificationDocument(
        id=document_id,
        content_type=content_type,
        size_bytes=len(content),
        content_encrypted=_encrypt(document_id, content),
        uploaded_at=datetime.now(UTC),
    )
    session.flush()
    result = qualification_out(qualification)
    audit(
        session,
        user,
        "qualification.document_added",
        "qualification",
        str(qualification_id),
        request,
        caregiver_id=str(qualification.caregiver_id),
    )
    session.commit()
    return result


def remove_document(
    session: Session, user: User, qualification_id: uuid.UUID, request: Request | None = None
) -> None:
    qualification = _own_open(session, user, qualification_id)
    if qualification.document is None:
        raise CaregiverNotFoundError("document not found")
    session.delete(qualification.document)
    audit(
        session,
        user,
        "qualification.document_removed",
        "qualification",
        str(qualification_id),
        request,
        caregiver_id=str(qualification.caregiver_id),
    )
    session.commit()


def own_document(session: Session, user: User, qualification_id: uuid.UUID) -> tuple[str, bytes]:
    document = session.scalar(
        select(QualificationDocument)
        .join(Qualification, Qualification.id == QualificationDocument.qualification_id)
        .join(Caregiver, Caregiver.id == Qualification.caregiver_id)
        .where(Qualification.id == qualification_id, Caregiver.user_id == user.id)
    )
    return _opened(document)


def document_for_staff(
    session: Session,
    actor: User,
    caregiver_id: uuid.UUID,
    qualification_id: uuid.UUID,
    request: Request | None = None,
) -> tuple[str, bytes]:
    """The view is in the audit log before the file leaves."""
    document = session.scalar(
        select(QualificationDocument)
        .join(Qualification, Qualification.id == QualificationDocument.qualification_id)
        .where(Qualification.id == qualification_id, Qualification.caregiver_id == caregiver_id)
    )
    opened = _opened(document)
    audit(
        session,
        actor,
        "qualification.document_viewed",
        "qualification",
        str(qualification_id),
        request,
        caregiver_id=str(caregiver_id),
    )
    session.commit()
    return opened


def _opened(document: QualificationDocument | None) -> tuple[str, bytes]:
    if document is None:
        raise CaregiverNotFoundError("document not found")
    try:
        return document.content_type, _decrypt(document)
    except InvalidTag:
        # SECRET_KEY has changed since the upload: the file has to be sent again.
        raise CaregiverConflictError("document cannot be opened any more: send it again") from None
