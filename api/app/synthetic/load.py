"""Load synthetic fixtures into the database (demo and local development only).

Wipes the demo tables first, so it can run every night to reset the public demo.
Demo staff accounts: admin@example.org / operatore@example.org, password from DEMO_PASSWORD.
"""

import os
from datetime import datetime
from typing import Any

from argon2 import PasswordHasher
from sqlalchemy import delete
from sqlalchemy.orm import Session

from app.db import get_engine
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


def caregiver_from_application(app: CaregiverApplicationIn) -> Caregiver:
    cg = Caregiver(
        first_name=app.first_name,
        last_name=app.last_name,
        birth_date=app.birth_date,
        gender=app.gender,
        email=str(app.email),
        phone=app.phone,
        municipality_code=app.municipality_code,
        max_distance_km=app.max_distance_km,
        has_driving_license=app.has_driving_license,
        has_car=app.has_car,
        ok_with_pets=app.ok_with_pets,
        smoker=app.smoker,
        cooking_styles=app.cooking_styles,
        diets_handled=list(app.diets_handled),
        bio=app.bio,
    )
    cg.languages = [CaregiverLanguage(language=x.language, level=x.level) for x in app.languages]
    cg.skills = [
        CaregiverSkill(skill=s.skill, years_experience=s.years_experience) for s in app.skills
    ]
    cg.qualifications = [
        Qualification(
            type=q.type,
            title=q.title,
            issuer=q.issuer,
            issued_on=q.issued_on,
            expires_on=q.expires_on,
        )
        for q in app.qualifications
    ]
    cg.availabilities = [
        Availability(
            type=a.type,
            weekdays=a.schedule.weekdays,
            start_time=a.schedule.start_time,
            end_time=a.schedule.end_time,
            available_from=a.period.start,
            available_until=a.period.end,
            min_weeks=a.min_weeks,
            max_weeks=a.max_weeks,
        )
        for a in app.availabilities
    ]
    return cg


def request_from_form(form: CareRequestIn, now: datetime) -> CareRequest:
    requester = Requester(
        first_name=form.requester.first_name,
        last_name=form.requester.last_name,
        email=str(form.requester.email),
        phone=form.requester.phone,
        relationship_to_recipient=form.requester.relationship_to_recipient,
        prefers_phone_call=form.requester.prefers_phone_call,
    )
    r = form.care_recipient
    recipient = CareRecipient(
        requester=requester,
        first_name=r.first_name,
        birth_year=r.birth_year,
        municipality_code=r.municipality_code,
        functional_needs=list(r.functional_needs),
        languages=r.languages,
        diet=list(r.diet),
        cooking_habits=r.cooking_habits,
        religious_practices_to_respect=r.religious_practices_to_respect,
        pets_at_home=r.pets_at_home,
        smoking_ok=r.smoking_ok,
    )
    return CareRequest(
        requester=requester,
        care_recipient=recipient,
        care_type=form.care_type,
        weekdays=form.schedule.weekdays,
        start_time=form.schedule.start_time,
        end_time=form.schedule.end_time,
        start_date=form.period.start,
        end_date=form.period.end,
        private_room_available=form.private_room_available,
        needs_driver=form.needs_driver,
        intimate_care_gender_preference=form.intimate_care_gender_preference,
        free_text=form.free_text,
        consent_declared_at=now,
    )


def load_all(
    data: dict[str, list[dict[str, Any]]], municipalities: list[dict[str, str]], now: datetime
) -> None:
    ph = PasswordHasher()
    demo_password = os.environ.get("DEMO_PASSWORD", "demo-password-123")
    with Session(get_engine()) as s, s.begin():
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
        for row in data["caregivers"]:
            cg = caregiver_from_application(
                CaregiverApplicationIn.model_validate(row["application"])
            )
            cg.status = row["status"]
            cg.ccnl_level = row["ccnl_level"]
            s.add(cg)
        for form in data["requests"]:
            req = request_from_form(CareRequestIn.model_validate(form), now)
            s.add(req)
    print(
        f"loaded {len(data['caregivers'])} caregivers, {len(data['requests'])} requests "
        f"(demo users: admin@example.org, operatore@example.org)"
    )
