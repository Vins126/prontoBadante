"""Load synthetic fixtures into the database (demo and local development only).

Wipes the demo tables first, so it can run every night to reset the public demo.
Demo staff accounts: admin@example.org / operatore@example.org, password from DEMO_PASSWORD.
"""

import os
import uuid
from datetime import datetime
from typing import Any

from argon2 import PasswordHasher
from sqlalchemy import delete, update
from sqlalchemy.orm import Session

from app.caregivers.service import caregiver_from_application
from app.db import get_engine
from app.families.service import request_from_form
from app.models import (
    AuditLog,
    Availability,
    Caregiver,
    CaregiverLanguage,
    CaregiverSkill,
    CareRecipient,
    CareRequest,
    Job,
    LlmCall,
    Match,
    MatchCandidate,
    Municipality,
    Qualification,
    Requester,
    User,
)
from app.models.enums import Role
from app.schemas.caregivers import CaregiverApplicationIn
from app.schemas.requests import CareRequestIn

WIPE_ORDER = [
    LlmCall,
    Job,
    AuditLog,
    MatchCandidate,
    Match,
    CareRequest,
    CareRecipient,
    Requester,
    Availability,
    CaregiverSkill,
    CaregiverLanguage,
    Qualification,
    Caregiver,
    User,
    Municipality,
]


# Namespace of the synthetic ids (uuid5): same seed, same ids on every load.
SYNTHETIC_NAMESPACE = uuid.UUID("6f1c2a3e-8a52-4f0b-9d0e-5b7a1c2d3e4f")


def load_all(
    data: dict[str, list[dict[str, Any]]], municipalities: list[dict[str, str]], now: datetime
) -> None:
    ph = PasswordHasher()
    demo_password = os.environ.get("DEMO_PASSWORD", "demo-password-123")
    with Session(get_engine()) as s, s.begin():
        # matches.selected_candidate_id points back to match_candidates (E3): clear it first.
        s.execute(update(Match).values(selected_candidate_id=None))
        for model in WIPE_ORDER:
            s.execute(delete(model))
        s.add_all(
            Municipality(
                istat_code=m["istat_code"],
                name=m["name"],
                province=m["province"],
                region=m["region"],
                cap=m["cap"],
                lat=float(m["lat"]),
                lon=float(m["lon"]),
            )
            for m in municipalities
        )
        s.flush()
        s.add_all(
            [
                User(
                    email="admin@example.org",
                    full_name="Admin Demo",
                    role=Role.ADMIN,
                    password_hash=ph.hash(demo_password),
                ),
                User(
                    email="operatore@example.org",
                    full_name="Operatore Demo",
                    role=Role.OPERATOR,
                    password_hash=ph.hash(demo_password),
                ),
            ]
        )
        for i, row in enumerate(data["caregivers"]):
            cg = caregiver_from_application(
                CaregiverApplicationIn.model_validate(row["application"])
            )
            # Stable ids: matching breaks score ties by caregiver id, and replayed LLM
            # recordings only match the prompts they were recorded from.
            cg.id = uuid.uuid5(SYNTHETIC_NAMESPACE, f"caregiver-{i}")
            cg.status = row["status"]
            cg.privacy_accepted_at = now
            cg.ccnl_level = row["ccnl_level"]
            s.add(cg)
        for i, form in enumerate(data["requests"]):
            req = request_from_form(CareRequestIn.model_validate(form), now)
            req.id = uuid.uuid5(SYNTHETIC_NAMESPACE, f"request-{i}")
            s.add(req)
    print(
        f"loaded {len(data['caregivers'])} caregivers, {len(data['requests'])} requests "
        f"(demo users: admin@example.org, operatore@example.org)"
    )
