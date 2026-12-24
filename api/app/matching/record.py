"""Record real model answers for the synthetic requests, so tests and CI can replay them.

Run ONCE, by a human, with a key (about 35 cents with Muse Ember 1.1, ADR 0006):

    LLM_MODE=record MATCHING_TODAY=2026-12-16 LLM_API_KEY=... uv run python -m app.matching.record

MATCHING_TODAY must be the date replay uses (`.env.example`, CI): prompts contain the
recipient's age and the valid qualifications, so they depend on the date.

It loads the seed-42 synthetic data into `<database>_recording`, a sibling of DATABASE_URL that
it creates and wipes (the data you work on stays untouched), runs every request through the
pipeline and saves each reply under api/tests/llm_recordings/<prompt>/<sha256>.json.
It also records request 0 again with `E2E_WEIGHTS` active: the I1 end-to-end test changes the
weights that way and matches that request, and the new ranking changes the explain prompt.
Answers already in the folder are reused, so an interrupted run resumes at no extra cost: after a
prompt change delete the old files first, then commit the new ones. Recordings contain no personal
data: prompts are anonymised.
"""

import uuid
from datetime import UTC, datetime

import psycopg
from alembic import command
from alembic.config import Config
from psycopg import sql
from sqlalchemy import func, make_url, select, update
from sqlalchemy.orm import Session

from app.config import API_DIR, get_settings
from app.db import get_engine
from app.matching.criteria import DEFAULT_WEIGHTS
from app.matching.pipeline import run_match
from app.models import CareRequest, ScoringWeights
from app.models.enums import RequestStatus
from app.synthetic.generate import _municipalities, generate
from app.synthetic.load import SYNTHETIC_NAMESPACE, load_all

# The weights the I1 end-to-end test saves before matching request 0 (web/e2e/mvp.spec.ts).
E2E_WEIGHTS = {
    **{c.value: w for c, w in DEFAULT_WEIGHTS.items()},
    "skills_fit": 0.30,
    "experience": 0.10,
}
E2E_REQUEST_ID = uuid.uuid5(SYNTHETIC_NAMESPACE, "request-0")


def use_recording_database() -> None:
    """Point this process at `<database>_recording`, created and migrated when needed."""
    settings = get_settings()
    url = make_url(settings.database_url)
    url = url.set(database=f"{url.database}_recording")
    server = url.set(drivername="postgresql", database="postgres")
    with psycopg.connect(server.render_as_string(hide_password=False), autocommit=True) as conn:
        found = conn.execute("SELECT 1 FROM pg_database WHERE datname = %s", [url.database])
        if found.fetchone() is None:
            conn.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(url.database or "")))
    settings.database_url = url.render_as_string(hide_password=False)
    get_engine.cache_clear()
    config = Config(str(API_DIR / "alembic.ini"))
    config.set_main_option("script_location", str(API_DIR / "migrations"))
    command.upgrade(config, "head")


def main() -> None:
    settings = get_settings()
    if settings.llm_mode != "record":
        raise SystemExit("set LLM_MODE=record (and LLM_API_KEY) to record real answers")
    if settings.matching_today is None:
        raise SystemExit("set MATCHING_TODAY (the date replay will use, see .env.example)")
    use_recording_database()
    load_all(generate(42, 200, 30), _municipalities(), now=datetime.now(UTC))
    with Session(get_engine()) as session:
        # The weights survive the wipe, and an earlier run left E2E_WEIGHTS active.
        session.execute(update(ScoringWeights).values(is_active=ScoringWeights.version == 1))
        session.commit()
        ids = session.scalars(select(CareRequest.id).order_by(CareRequest.created_at)).all()
        for i, request_id in enumerate(ids, start=1):
            request = session.get(CareRequest, request_id)
            assert request is not None
            request.status = RequestStatus.IN_REVIEW
            session.commit()
            match_id = run_match(session, request_id)
            print(f"{i}/{len(ids)} request {request_id} -> match {match_id}")

        # Same as the admin saving new weights in the end-to-end test.
        session.execute(update(ScoringWeights).values(is_active=False))
        version = (session.scalar(select(func.max(ScoringWeights.version))) or 0) + 1
        session.add(ScoringWeights(version=version, weights=E2E_WEIGHTS, is_active=True))
        session.commit()
        match_id = run_match(session, E2E_REQUEST_ID)
        print(f"e2e weights: request {E2E_REQUEST_ID} -> match {match_id}")


if __name__ == "__main__":
    main()
