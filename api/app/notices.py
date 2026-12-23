"""Short emails that tell people something happened (#100).

The action and its notice are saved in one transaction, as a job without names or addresses; the
worker sends it. So a mail server that is down never stops an action, and an action that fails
sends nothing. A notice says that something happened and where to look: never what is in it.
"""

import logging
import uuid
from datetime import UTC, datetime
from enum import StrEnum

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.mail import MailError, send_email
from app.models import Caregiver, Job, User
from app.models.enums import CaregiverStatus, Role

log = logging.getLogger("notices")

JOB_KIND = "notice"
# About a day of attempts, at most one an hour: longer than most outages of a mail server.
MAX_ATTEMPTS = 30
MAX_WAIT_SECONDS = 3600


class Notice(StrEnum):
    APPLICATION_RECEIVED = "application_received"
    APPROVED = "approved"
    REACTIVATED = "reactivated"
    REJECTED = "rejected"
    SUSPENDED = "suspended"
    NEW_REQUEST = "new_request"
    CAREGIVER_ANSWERED = "caregiver_answered"
    MATCH_FAILED = "match_failed"


# Subject, text, page. Fixed texts: nothing about a person can end up in them.
_TEXTS: dict[Notice, tuple[str, str, str]] = {
    Notice.APPLICATION_RECEIVED: (
        "abbiamo ricevuto la tua candidatura",
        "abbiamo ricevuto la tua candidatura. Un operatore la guarderà e ti contatterà per un "
        "colloquio.\n\nPuoi vedere e correggere il tuo profilo qui:",
        "/badante",
    ),
    Notice.APPROVED: (
        "il tuo profilo è attivo",
        "il tuo profilo è attivo: da oggi possiamo proporti alle famiglie. Quando c'è un lavoro "
        "adatto a te ti scriviamo.\n\nTieni aggiornati i giorni e gli orari in cui sei libera qui:",
        "/badante",
    ),
    Notice.REACTIVATED: (
        "il tuo profilo è di nuovo attivo",
        "il tuo profilo è di nuovo attivo: possiamo proporti alle famiglie.\n\n"
        "Controlla che giorni e orari siano giusti:",
        "/badante",
    ),
    Notice.REJECTED: (
        "la tua candidatura",
        "abbiamo guardato la tua candidatura e per ora non possiamo accettarla. "
        "Per saperne di più parla con un operatore.\n\nIl tuo profilo resta qui:",
        "/badante",
    ),
    Notice.SUSPENDED: (
        "il tuo profilo è in pausa",
        "il tuo profilo è in pausa: per ora non ti proponiamo alle famiglie. "
        "Per riattivarlo parla con un operatore.\n\nIl tuo profilo resta qui:",
        "/badante",
    ),
    Notice.NEW_REQUEST: (
        "nuova richiesta",
        "è arrivata una nuova richiesta di assistenza. La trovi qui:",
        "/operatore/richieste/{id}",
    ),
    Notice.CAREGIVER_ANSWERED: (
        "una badante ha risposto",
        "una badante ha risposto a una proposta di lavoro. Vedi la risposta qui:",
        "/operatore/richieste/{id}",
    ),
    Notice.MATCH_FAILED: (
        "una ricerca non è riuscita",
        "una ricerca di badanti si è fermata per un errore. Puoi farla ripartire da qui:",
        "/operatore/richieste/{id}",
    ),
}

# A notice sent late must still be true.
_STILL_TRUE: dict[Notice, frozenset[CaregiverStatus]] = {
    Notice.APPLICATION_RECEIVED: frozenset({CaregiverStatus.CANDIDATE}),
    Notice.APPROVED: frozenset({CaregiverStatus.ACTIVE, CaregiverStatus.BUSY}),
    Notice.REACTIVATED: frozenset({CaregiverStatus.ACTIVE, CaregiverStatus.BUSY}),
    Notice.REJECTED: frozenset({CaregiverStatus.REJECTED}),
    Notice.SUSPENDED: frozenset({CaregiverStatus.SUSPENDED}),
}


def tell_caregiver(session: Session, caregiver_id: uuid.UUID, notice: Notice) -> None:
    """Queue it in the caller's transaction."""
    payload: dict[str, object] = {"notice": notice.value, "caregiver_id": str(caregiver_id)}
    session.add(Job(kind=JOB_KIND, payload=payload))


def tell_staff(
    session: Session, request_id: uuid.UUID, notice: Notice, only: uuid.UUID | None = None
) -> None:
    """Queue one email for each account that wants them, in the caller's transaction.

    `only`: who is following the request. Without that person, everybody.
    """
    wanting = select(User.id).where(
        User.role.in_([Role.OPERATOR, Role.ADMIN]), User.is_active, User.email_notices
    )
    users = list(session.scalars(wanting))
    for user_id in [only] if only in users else users:
        payload: dict[str, object] = {
            "notice": notice.value,
            "user_id": str(user_id),
            "request_id": str(request_id),
        }
        session.add(Job(kind=JOB_KIND, payload=payload))


def _recipient(session: Session, notice: Notice, payload: dict[str, object]) -> tuple[str, str]:
    """Address and first name as they are now; empty when the notice is no longer due."""
    if "caregiver_id" in payload:
        caregiver = session.get(Caregiver, uuid.UUID(str(payload["caregiver_id"])))
        if caregiver is not None and caregiver.status in _STILL_TRUE[notice]:
            return caregiver.email, caregiver.first_name.strip()
        return "", ""
    user = session.get(User, uuid.UUID(str(payload["user_id"])))
    if user is not None and user.is_active and user.email_notices:
        return user.email, user.full_name.split()[0]
    return "", ""


def render(notice: Notice, first_name: str, request_id: object = "") -> tuple[str, str]:
    subject, text, page = _TEXTS[notice]
    link = get_settings().web_base_url.rstrip("/") + page.format(id=request_id)
    body = f"Ciao {first_name},\n\n{text}\n\n{link}\n\n"
    if page != "/badante":
        body += "Se non vuoi più questi avvisi, toglili dalla pagina Il tuo account.\n\n"
    return f"prontoBadante: {subject}", body + "Il team di prontoBadante\n"


def send(session: Session, job_id: uuid.UUID) -> None:
    """Send a claimed notice. Raises `MailError` when it certainly did not leave.

    `progress` is saved before the server is called: if the worker dies after that, nobody knows
    whether the email left, and the job is given up instead of sending it twice.
    """
    job = session.get_one(Job, job_id)
    notice = Notice(str(job.payload["notice"]))
    address, first_name = _recipient(session, notice, job.payload)
    if not address:
        session.commit()
        return
    subject, body = render(notice, first_name, job.payload.get("request_id", ""))
    job.progress = 50
    job.locked_at = datetime.now(UTC)
    session.commit()
    try:
        send_email(address, subject, body)
    except MailError:
        job.progress = 0
        session.commit()
        raise
