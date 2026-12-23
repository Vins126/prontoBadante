"""Background worker: claims jobs from the `jobs` table (FOR UPDATE SKIP LOCKED) and runs them.

Handlers are idempotent and call the LLM outside DB transactions. A worker that is asked to stop
(restart, update) puts its job back in the queue. A job whose worker died without a warning
(`running` with a stale lock) is claimed again. After MAX_ATTEMPTS the job and its match fail.

Run: `uv run python -m app.worker`
"""

import logging
import os
import signal
import socket
import time
import uuid
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from types import FrameType

import httpx
from sqlalchemy import and_, or_, select, text, update
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app import daily, notices
from app.config import get_settings
from app.db import get_engine
from app.llm import LlmClient, MissingRecordingError, get_llm_client
from app.matching import service
from app.models import Job
from app.models.enums import JobStatus

logging.basicConfig(level=logging.INFO, format='{"level":"%(levelname)s","msg":"%(message)s"}')
log = logging.getLogger("worker")
logging.getLogger("httpx").setLevel(logging.WARNING)  # it logs whole URLs, tokens included

MAX_ATTEMPTS = 3
LOCK_TIMEOUT = timedelta(minutes=10)
POLL_SECONDS = 2.0
HEARTBEAT_SECONDS = 60.0
SCHEDULE_SECONDS = 60.0


def _now() -> datetime:
    return datetime.now(UTC)


class Heartbeat:
    """Tells the monitor that the main loop is moving. Called from it, not from a thread of its
    own: a stuck worker must go silent. Never fails: the monitor may be down too."""

    def __init__(self, url: str) -> None:
        self._url = url
        self._last = -HEARTBEAT_SECONDS

    def beat(self) -> None:
        now = time.monotonic()
        if not self._url or now - self._last < HEARTBEAT_SECONDS:
            return
        self._last = now
        try:
            httpx.get(self._url, timeout=5.0).raise_for_status()
        except httpx.HTTPError as exc:
            log.warning("heartbeat not delivered: %s", type(exc).__name__)


def _match_of(job: Job) -> uuid.UUID | None:
    return service.job_match_id(job) if job.kind == service.JOB_KIND else None


def _max_attempts(job: Job) -> int:
    return notices.MAX_ATTEMPTS if job.kind == notices.JOB_KIND else MAX_ATTEMPTS


def _may_have_left(job: Job) -> bool:
    return job.kind == notices.JOB_KIND and job.progress > 0


def claim(session: Session, worker_id: str) -> uuid.UUID | None:
    """Lock one runnable job, mark it running and return its id (commits)."""
    now = _now()
    job = session.scalar(
        select(Job)
        .where(
            Job.kind.in_([service.JOB_KIND, daily.JOB_KIND, notices.JOB_KIND]),
            or_(
                and_(Job.status == JobStatus.QUEUED, Job.run_after <= now),
                and_(Job.status == JobStatus.RUNNING, Job.locked_at < now - LOCK_TIMEOUT),
            ),
        )
        .order_by(Job.created_at)
        .limit(1)
        .with_for_update(skip_locked=True)
    )
    if job is None:
        session.rollback()
        return None
    in_doubt = job.status is JobStatus.RUNNING and _may_have_left(job)
    if in_doubt or job.attempts >= _max_attempts(job):
        # Its worker died on the last attempt, so `run_job` never got to give up on it; or while
        # an email was leaving, and a second one is worse than none.
        error = f"worker stopped during attempt {job.attempts}"
        job.status = JobStatus.FAILED
        job.last_error = error
        job.finished_at = now
        match_id = _match_of(job)
        session.commit()
        if match_id is not None:
            service.fail_match(session, match_id, error)
        return claim(session, worker_id)
    job.status = JobStatus.RUNNING
    job.locked_at = now
    job.locked_by = worker_id
    job.attempts += 1
    job.progress = 0
    job_id = job.id
    session.commit()
    return job_id


def _set_progress(
    job_id: uuid.UUID, heartbeat: Heartbeat | None = None
) -> Callable[[int, str], None]:
    def update(percent: int, message: str) -> None:
        with Session(get_engine()) as s, s.begin():
            job = s.get(Job, job_id)
            if job is not None:
                job.progress = max(0, min(100, percent))
                job.progress_message = message[:200]
                job.locked_at = _now()  # heartbeat
        if heartbeat is not None:
            heartbeat.beat()  # a long job is not a stopped worker

    return update


def run_job(
    session: Session,
    job_id: uuid.UUID,
    client: LlmClient,
    progress: Callable[[int, str], None] | None = None,
) -> JobStatus:
    """Run a claimed job; on error requeue it (backoff) or fail it for good."""
    job = session.get(Job, job_id)
    assert job is not None
    match_id = _match_of(job)
    kind = job.kind
    session.commit()
    try:
        if kind == notices.JOB_KIND:
            notices.send(session, job_id)
        elif match_id is None:
            daily.run(session)
        else:
            service.execute_match(
                session, match_id, client, progress=progress or _set_progress(job_id)
            )
    except Exception as exc:
        session.rollback()
        error = f"{type(exc).__name__}: {exc}"[:1000]
        log.warning("job %s attempt failed: %s", job_id, type(exc).__name__)
        job = session.get(Job, job_id)
        assert job is not None
        job.last_error = error
        # Replay mode has no answer for this request and never will: retrying is pointless.
        if job.attempts >= _max_attempts(job) or isinstance(exc, MissingRecordingError):
            job.status = JobStatus.FAILED
            job.finished_at = _now()
            session.commit()
            if match_id is not None:
                service.fail_match(session, match_id, error)
            return JobStatus.FAILED
        job.status = JobStatus.QUEUED
        wait = min(10 * 2**job.attempts, notices.MAX_WAIT_SECONDS)
        job.run_after = _now() + timedelta(seconds=wait)
        job.locked_at = None
        job.locked_by = None
        session.commit()
        return JobStatus.QUEUED
    job = session.get(Job, job_id)
    assert job is not None
    job.status = JobStatus.DONE
    job.progress = 100
    job.progress_message = "Completato"
    job.finished_at = _now()
    job.last_error = None
    session.commit()
    return JobStatus.DONE


def run_once(worker_id: str, client: LlmClient, heartbeat: Heartbeat | None = None) -> bool:
    """Claim and run at most one job. Returns False when there was nothing to do."""
    with Session(get_engine()) as session:
        job_id = claim(session, worker_id)
        if job_id is None:
            return False
        run_job(session, job_id, client, _set_progress(job_id, heartbeat))
        return True


def schedule_daily() -> None:
    """Never stops the worker: a failure is tried again at the next minute."""
    try:
        with Session(get_engine()) as session:
            daily.ensure_scheduled(session)
    except SQLAlchemyError as exc:
        log.warning("daily run not scheduled: %s", type(exc).__name__)


def release_jobs(worker_id: str) -> int:
    """Put back in the queue the jobs this worker is running: a restart is not a failed attempt."""
    with Session(get_engine()) as session, session.begin():
        # The interrupted code may hold the row in its own open transaction: do not wait for it,
        # the job is claimed again when its lock goes stale.
        session.execute(text("SET LOCAL lock_timeout = '2s'"))
        released = session.scalars(
            update(Job)
            .where(
                Job.status == JobStatus.RUNNING,
                Job.locked_by == worker_id,
                # An email that may have left: `claim` gives up on it when the lock goes stale.
                ~and_(Job.kind == notices.JOB_KIND, Job.progress > 0),
            )
            .values(
                status=JobStatus.QUEUED,
                attempts=Job.attempts - 1,
                run_after=_now(),
                locked_at=None,
                locked_by=None,
            )
            .returning(Job.id)
        ).all()
    return len(released)


def _stop_on_sigterm(worker_id: str) -> None:
    def stop(_signal: int, _frame: FrameType | None) -> None:
        try:
            log.info("worker %s stopping, jobs released: %d", worker_id, release_jobs(worker_id))
        except Exception as exc:
            log.warning("could not release jobs: %s", type(exc).__name__)
        # Not sys.exit: LLM calls still running in other threads would delay it past the grace
        # period of `docker compose stop`.
        logging.shutdown()
        os._exit(0)

    signal.signal(signal.SIGTERM, stop)


def main() -> None:
    worker_id = f"{socket.gethostname()}:{os.getpid()}"
    _stop_on_sigterm(worker_id)
    client = get_llm_client()
    log.info("worker %s started", worker_id)
    heartbeat = Heartbeat(get_settings().worker_heartbeat_url.get_secret_value())
    next_look = 0.0
    while True:
        heartbeat.beat()
        if time.monotonic() >= next_look:
            next_look = time.monotonic() + SCHEDULE_SECONDS
            schedule_daily()
        if not run_once(worker_id, client, heartbeat):
            time.sleep(POLL_SECONDS)


if __name__ == "__main__":
    main()
