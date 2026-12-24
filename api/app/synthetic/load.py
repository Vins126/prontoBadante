"""Load synthetic fixtures into the database (demo and local development only).

`load_if_empty` runs at every start of the stack and never touches existing data. `load_all`
wipes the demo tables first: only for an explicit reset (`--reset`), tests and recordings.
Demo staff accounts: admin@example.org / operatore@example.org, password from DEMO_PASSWORD.
"""

import os
import uuid
from datetime import datetime, timedelta
from typing import Any

from argon2 import PasswordHasher
from sqlalchemy import delete, func, select, update
from sqlalchemy.orm import Session

from app.caregivers.service import caregiver_from_application
from app.db import get_engine
from app.families.service import request_from_form
from app.matching.criteria import DEFAULT_WEIGHTS
from app.models import (
    AuditLog,
    Availability,
    CallbackRequest,
    Caregiver,
    CaregiverLanguage,
    CaregiverSkill,
    CareRecipient,
    CareRequest,
    Job,
    LlmCall,
    Match,
    MatchCandidate,
    MatchScore,
    Municipality,
    PastOutcome,
    PhoneDraft,
    Qualification,
    QualificationDocument,
    RememberedDevice,
    Requester,
    RequestNote,
    ScoringWeights,
    User,
)
from app.models.enums import CaregiverStatus, Role
from app.municipalities import all_municipalities, upsert_municipalities
from app.schemas.caregivers import CaregiverApplicationIn
from app.schemas.requests import CareRequestIn

WIPE_ORDER = [
    PhoneDraft,
    CallbackRequest,
    PastOutcome,
    LlmCall,
    Job,
    AuditLog,
    MatchCandidate,
    MatchScore,
    Match,
    RequestNote,
    CareRequest,
    CareRecipient,
    Requester,
    Availability,
    CaregiverSkill,
    CaregiverLanguage,
    QualificationDocument,
    Qualification,
    Caregiver,
    RememberedDevice,
    User,
    Municipality,
]


# Namespace of the synthetic ids (uuid5): same seed, same ids on every load.
SYNTHETIC_NAMESPACE = uuid.UUID("6f1c2a3e-8a52-4f0b-9d0e-5b7a1c2d3e4f")


BETWEEN_REQUESTS = timedelta(hours=5)


def ensure_active_weights(session: Session) -> None:
    """Restore the default weights when none is active. Weights saved by an admin stay."""
    if session.scalar(select(ScoringWeights.version).where(ScoringWeights.is_active)) is None:
        version = (session.scalar(select(func.max(ScoringWeights.version))) or 0) + 1
        weights = {criterion.value: weight for criterion, weight in DEFAULT_WEIGHTS.items()}
        session.add(ScoringWeights(version=version, weights=weights, is_active=True))


def load_reference_data(session: Session, demo_municipalities: list[dict[str, str]]) -> None:
    """Municipalities and default weights: safe to refresh on a database in use."""
    # The whole country for the forms, then the demo towns with their own coordinates: the
    # distances in the recorded LLM prompts come from them.
    upsert_municipalities(session, all_municipalities())
    upsert_municipalities(session, demo_municipalities)
    ensure_active_weights(session)


def load_if_empty(
    data: dict[str, list[dict[str, Any]]], municipalities: list[dict[str, str]], now: datetime
) -> bool:
    """Load the demo data only into a database nobody has used yet. Returns True when loaded.

    Accounts (with their 2FA), requests, caregivers and proposals survive every restart.
    """
    with Session(get_engine()) as s, s.begin():
        in_use = any(
            s.scalar(select(model.id).limit(1)) is not None
            for model in (User, Caregiver, CareRequest)
        )
        if in_use:
            load_reference_data(s, municipalities)
    if in_use:
        print("database already in use: existing data kept (use --reset to start over)")
        return False
    load_all(data, municipalities, now)
    return True


def load_all(
    data: dict[str, list[dict[str, Any]]], municipalities: list[dict[str, str]], now: datetime
) -> None:
    """Wipe everything and load the demo data again, staff accounts and their 2FA included."""
    ph = PasswordHasher()
    demo_password = os.environ.get("DEMO_PASSWORD", "demo-password-123")
    with Session(get_engine()) as s, s.begin():
        # matches.selected_candidate_id points back to match_candidates (E3): clear it first.
        s.execute(update(Match).values(selected_candidate_id=None))
        for model in WIPE_ORDER:
            s.execute(delete(model))
        load_reference_data(s, municipalities)
        operator = User(
            id=uuid.uuid5(SYNTHETIC_NAMESPACE, "operator"),
            email="operatore@example.org",
            full_name="Operatore Demo",
            role=Role.OPERATOR,
            password_hash=ph.hash(demo_password),
        )
        s.add_all(
            [
                User(
                    email="admin@example.org",
                    full_name="Admin Demo",
                    role=Role.ADMIN,
                    password_hash=ph.hash(demo_password),
                ),
                operator,
            ]
        )
        s.flush()
        for i, row in enumerate(data["caregivers"]):
            cg = caregiver_from_application(
                CaregiverApplicationIn.model_validate(row["application"])
            )
            # Stable ids: matching breaks score ties by caregiver id, and replayed LLM
            # recordings only match the prompts they were recorded from.
            cg.id = uuid.uuid5(SYNTHETIC_NAMESPACE, f"caregiver-{i}")
            cg.status = CaregiverStatus(row["status"])
            # Applications of the last weeks still to review, the others from the last months.
            waiting = cg.status is CaregiverStatus.CANDIDATE
            applied = now - timedelta(days=i % 14 if waiting else 30 + i)
            cg.created_at = cg.privacy_accepted_at = applied
            cg.ccnl_level = row["ccnl_level"]
            if not waiting:
                # An operator checks the titles before approving (caregivers/review.py).
                for qualification in cg.qualifications:
                    qualification.verified_by = operator.id
                    qualification.verified_at = applied + timedelta(days=7)
            s.add(cg)
        for i, form in enumerate(data["requests"]):
            # Arrived over the last days, not all in the same minute.
            arrived = now - BETWEEN_REQUESTS * (len(data["requests"]) - 1 - i)
            req = request_from_form(CareRequestIn.model_validate(form), arrived)
            req.id = uuid.uuid5(SYNTHETIC_NAMESPACE, f"request-{i}")
            s.add(req)
    print(
        f"loaded {len(data['caregivers'])} caregivers, {len(data['requests'])} requests "
        f"(demo users: admin@example.org, operatore@example.org)"
    )
