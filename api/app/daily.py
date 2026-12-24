"""The work of every night, on the same `jobs` table as the matches (#101).

Every worker asks for the run of the day; a unique index keeps one. The run looks at the state of
the data, never at "yesterday": if the server was off for a week, one run does it all.
"""

import logging
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.auth import devices
from app.families.callbacks import forget_expired
from app.families.replacement import end_finished_replacements
from app.models import Job
from app.phone import drafts
from app.retention import erase_expired

log = logging.getLogger("daily")

JOB_KIND = "daily"
ROME = ZoneInfo("Europe/Rome")
# After the hour that a clock change skips or repeats, so it happens exactly once a day.
RUN_AT = time(3, 0)


def day_to_run(now: datetime) -> date:
    """The last day whose 03:00 in Rome has passed."""
    local = now.astimezone(ROME)
    return local.date() if local.time() >= RUN_AT else local.date() - timedelta(days=1)


def ensure_scheduled(session: Session, now: datetime | None = None) -> bool:
    """Queue the run of the day unless it is already there. Commits. True: this call added it."""
    day = day_to_run(now or datetime.now(UTC))
    added = session.scalar(
        insert(Job)
        .values(kind=JOB_KIND, payload={"day": day.isoformat()})
        .on_conflict_do_nothing(
            index_elements=[text("(payload ->> 'day')")], index_where=text("kind = 'daily'")
        )
        .returning(Job.id)
    )
    session.commit()
    return added is not None


def run(session: Session) -> None:
    """Every step can be repeated: a retry finds nothing left to do."""
    callbacks = forget_expired(session) + drafts.forget_expired(session)
    devices.forget_expired(session)
    session.commit()
    replacements = end_finished_replacements(session, datetime.now(ROME).date())
    requests, applications = erase_expired(session)
    log.info(
        "daily run: ended %d replacements, erased %d callbacks, %d requests, %d applications",
        replacements,
        callbacks,
        requests,
        applications,
    )
