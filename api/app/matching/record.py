"""Record real model answers for the synthetic requests, so tests and CI can replay them.

Run ONCE, by a human, with a key (costs a few cents with Muse Ember):

    LLM_MODE=record MATCHING_TODAY=2026-12-16 LLM_API_KEY=... uv run python -m app.matching.record

MATCHING_TODAY must be the date replay uses (`.env.example`, CI): prompts contain the
recipient's age and the valid qualifications, so they depend on the date.

It loads the seed-42 synthetic data into DATABASE_URL (wiping it), runs every request through
the pipeline and saves each reply under api/tests/llm_recordings/<prompt>/<sha256>.json.
Commit the new files. Recordings contain no personal data: prompts are anonymised.
"""

from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_engine
from app.matching.pipeline import run_match
from app.models import CareRequest
from app.models.enums import RequestStatus
from app.synthetic.generate import _municipalities, generate
from app.synthetic.load import load_all


def main() -> None:
    settings = get_settings()
    if settings.llm_mode != "record":
        raise SystemExit("set LLM_MODE=record (and LLM_API_KEY) to record real answers")
    if settings.matching_today is None:
        raise SystemExit("set MATCHING_TODAY (the date replay will use, see .env.example)")
    load_all(generate(42, 200, 30), _municipalities(), now=datetime.now(UTC))
    with Session(get_engine()) as session:
        ids = session.scalars(select(CareRequest.id).order_by(CareRequest.created_at)).all()
        for i, request_id in enumerate(ids, start=1):
            request = session.get(CareRequest, request_id)
            assert request is not None
            request.status = RequestStatus.IN_REVIEW
            session.commit()
            match_id = run_match(session, request_id)
            print(f"{i}/{len(ids)} request {request_id} -> match {match_id}")


if __name__ == "__main__":
    main()
