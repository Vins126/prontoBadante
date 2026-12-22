"""Background worker: claims jobs from the `jobs` table (FOR UPDATE SKIP LOCKED) and runs them.

Handlers are idempotent and call the LLM outside DB transactions. A job whose worker died
(`running` with a stale lock) is claimed again. After MAX_ATTEMPTS the job and its match fail.

Run: `uv run python -m app.worker`
"""

import logging
import os
import socket
import time
import uuid
from collections.abc import Callable
from datetime import UTC, datetime, timedelta

from sqlalchemy import and_, or_, select
from sqlalchemy.orm import Session

from app.db import get_engine
from app.llm import LlmClient, MissingRecordingError, get_llm_client
from app.matching import service
from app.models import Job
from app.models.enums import JobStatus

logging.basicConfig(level=logging.INFO, format='{"level":"%(levelname)s","msg":"%(message)s"}')
log = logging.getLogger("worker")

MAX_ATTEMPTS = 3
LOCK_TIMEOUT = timedelta(minutes=10)
POLL_SECONDS = 2.0


def _now() -> datetime:
    return datetime.now(UTC)


def claim(session: Session, worker_id: str) -> uuid.UUID | None:
    """Lock one runnable job, mark it running and return its id (commits)."""
    now = _now()
    job = session.scalar(
        select(Job)
        .where(
            Job.kind == service.JOB_KIND,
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
    if job.attempts >= MAX_ATTEMPTS:
        # Its worker died on the last attempt, so `run_job` never got to give up on it.
        error = f"worker stopped during attempt {job.attempts}"
        job.status = JobStatus.FAILED
        job.last_error = error
        job.finished_at = now
        match_id = service.job_match_id(job)
        session.commit()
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


def _set_progress(job_id: uuid.UUID) -> Callable[[int, str], None]:
    def update(percent: int, message: str) -> None:
        with Session(get_engine()) as s, s.begin():
            job = s.get(Job, job_id)
            if job is not None:
                job.progress = max(0, min(100, percent))
                job.progress_message = message[:200]
                job.locked_at = _now()  # heartbeat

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
    match_id = service.job_match_id(job)
    session.commit()
    try:
        service.execute_match(session, match_id, client, progress=progress or _set_progress(job_id))
    except Exception as exc:
        session.rollback()
        error = f"{type(exc).__name__}: {exc}"[:1000]
        log.warning("job %s attempt failed: %s", job_id, type(exc).__name__)
        job = session.get(Job, job_id)
        assert job is not None
        job.last_error = error
        # Replay mode has no answer for this request and never will: retrying is pointless.
        if job.attempts >= MAX_ATTEMPTS or isinstance(exc, MissingRecordingError):
            job.status = JobStatus.FAILED
            job.finished_at = _now()
            session.commit()
            service.fail_match(session, match_id, error)
            return JobStatus.FAILED
        job.status = JobStatus.QUEUED
        job.run_after = _now() + timedelta(seconds=10 * 2**job.attempts)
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


def run_once(worker_id: str, client: LlmClient) -> bool:
    """Claim and run at most one job. Returns False when there was nothing to do."""
    with Session(get_engine()) as session:
        job_id = claim(session, worker_id)
        if job_id is None:
            return False
        run_job(session, job_id, client)
        return True


def main() -> None:
    worker_id = f"{socket.gethostname()}:{os.getpid()}"
    client = get_llm_client()
    log.info("worker %s started", worker_id)
    while True:
        if not run_once(worker_id, client):
            time.sleep(POLL_SECONDS)


if __name__ == "__main__":
    main()
