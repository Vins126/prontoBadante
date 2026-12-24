"""Changes to a caregiver's profile after the application (#88).

The caregiver changes her own profile; an operator changes contacts and distance for her. Every
change writes an audit row with the names of the changed fields, never their values.
"""

import uuid
from datetime import UTC, datetime
from typing import Any

from fastapi import Request
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.addresses import address_columns
from app.audit import audit
from app.caregivers.service import (
    CAREGIVER_PROFILE,
    CaregiverConflictError,
    CaregiverNotFoundError,
    CaregiverValidationError,
    allows_activation,
    caregiver_out,
    email_taken,
    qualification_out,
    validate_languages_and_skills,
)
from app.geocoding import is_near_municipality
from app.models import (
    Caregiver,
    CaregiverLanguage,
    CaregiverSkill,
    Municipality,
    Qualification,
    User,
)
from app.models.enums import CaregiverStatus
from app.schemas.caregivers import (
    CaregiverContactsIn,
    CaregiverOut,
    CaregiverProfileIn,
    QualificationIn,
    QualificationOut,
)
from app.schemas.common import AddressIn

# An operator met them and approved those skills: a change has to be looked at again.
_APPROVED = {CaregiverStatus.ACTIVE, CaregiverStatus.BUSY, CaregiverStatus.SUSPENDED}
_NO_ADDRESS: dict[str, Any] = dict.fromkeys(("street", "house_number", "postal_code", "lat", "lon"))


def _locked(session: Session, condition: Any) -> tuple[Caregiver, str]:
    row = session.execute(
        CAREGIVER_PROFILE.where(condition).with_for_update(of=Caregiver)
    ).one_or_none()
    if row is None:
        raise CaregiverNotFoundError("caregiver profile not found")
    caregiver, municipality_name = row
    return caregiver, municipality_name


def own_profile(session: Session, user: User) -> CaregiverOut:
    """What the caregiver sees of herself: without the operators' internal note."""
    row = session.execute(CAREGIVER_PROFILE.where(Caregiver.user_id == user.id)).one_or_none()
    if row is None:
        raise CaregiverNotFoundError("caregiver profile not found")
    return caregiver_out(session, *row).model_copy(update={"review_note": None})


def _place_columns(
    session: Session, municipality_code: str, address: AddressIn | None
) -> dict[str, Any]:
    if session.get(Municipality, municipality_code) is None:
        raise CaregiverValidationError("unknown municipality_code")
    if address and not is_near_municipality(municipality_code, address.lat, address.lon):
        raise CaregiverValidationError("address is not in the municipality")
    return {"municipality_code": municipality_code} | _NO_ADDRESS | address_columns(address)


def _apply(caregiver: Caregiver, values: dict[str, Any]) -> list[str]:
    """Set the new values and return the names of the fields that really changed."""
    changed = [name for name, value in values.items() if getattr(caregiver, name) != value]
    for name in changed:
        setattr(caregiver, name, values[name])
    return sorted(changed)


def update_own_profile(
    session: Session, user: User, body: CaregiverProfileIn, request: Request | None = None
) -> CaregiverOut:
    validate_languages_and_skills(body.languages, body.skills)
    place = _place_columns(session, body.municipality_code, body.address)
    caregiver, _ = _locked(session, Caregiver.user_id == user.id)
    changed = _apply(
        caregiver,
        {
            "phone": body.phone,
            **place,
            "max_distance_km": body.max_distance_km,
            "has_driving_license": body.has_driving_license,
            "has_car": body.has_car,
            "ok_with_pets": body.ok_with_pets,
            "smoker": body.smoker,
            "cooking_styles": body.cooking_styles,
            "diets_handled": body.diets_handled,
            "bio": body.bio,
        },
    )
    languages = {item.language: item.level for item in body.languages}
    if languages != {item.language: item.level for item in caregiver.languages}:
        # Rows that stay are updated: replacing them would insert the same key before the delete.
        kept = {item.language: item for item in caregiver.languages}
        for code, level in languages.items():
            if code in kept:
                kept[code].level = level
            else:
                caregiver.languages.append(CaregiverLanguage(language=code, level=level))
        for code, language in kept.items():
            if code not in languages:
                caregiver.languages.remove(language)
        changed.append("languages")
    skills = {item.skill: item.years_experience for item in body.skills}
    if skills != {item.skill: item.years_experience for item in caregiver.skills}:
        have = {item.skill: item for item in caregiver.skills}
        for name, years in skills.items():
            if name in have:
                have[name].years_experience = years
            else:
                caregiver.skills.append(CaregiverSkill(skill=name, years_experience=years))
        for name, skill in have.items():
            if name not in skills:
                caregiver.skills.remove(skill)
        changed.append("skills")
        if caregiver.status in _APPROVED:
            caregiver.skills_changed_at = datetime.now(UTC)
    _commit_change(session, caregiver, changed, user, request)
    return own_profile(session, user)


def _commit_change(
    session: Session,
    caregiver: Caregiver,
    changed: list[str],
    actor: User,
    request: Request | None,
) -> None:
    if changed:
        audit(
            session,
            actor,
            "caregiver.updated",
            "caregiver",
            str(caregiver.id),
            request,
            fields=sorted(changed),
        )
    session.commit()


def add_qualification(
    session: Session, user: User, body: QualificationIn, request: Request | None = None
) -> QualificationOut:
    """Always unverified: an operator has to see the original."""
    caregiver, _ = _locked(session, Caregiver.user_id == user.id)
    qualification = Qualification(
        type=body.type,
        title=body.title,
        issuer=body.issuer,
        issued_on=body.issued_on,
        expires_on=body.expires_on,
    )
    caregiver.qualifications.append(qualification)
    session.flush()
    result = qualification_out(qualification)
    audit(
        session,
        user,
        "qualification.added",
        "qualification",
        str(qualification.id),
        request,
        caregiver_id=str(caregiver.id),
    )
    session.commit()
    return result


def remove_qualification(
    session: Session, user: User, qualification_id: uuid.UUID, request: Request | None = None
) -> None:
    """A verified one is replaced by adding the new one first, never edited."""
    caregiver, _ = _locked(session, Caregiver.user_id == user.id)
    qualification = next((q for q in caregiver.qualifications if q.id == qualification_id), None)
    if qualification is None:
        raise CaregiverNotFoundError("qualification not found")
    others = [q for q in caregiver.qualifications if q is not qualification]
    if (
        caregiver.status in _APPROVED
        and allows_activation(qualification)
        and not any(allows_activation(q) for q in others)
    ):
        raise CaregiverConflictError(
            "last verified main qualification: add the new one and have it verified first"
        )
    caregiver.qualifications.remove(qualification)
    audit(
        session,
        user,
        "qualification.removed",
        "qualification",
        str(qualification_id),
        request,
        caregiver_id=str(caregiver.id),
        was_verified=qualification.verified_at is not None,
    )
    session.commit()


def update_contacts(
    session: Session,
    caregiver_id: uuid.UUID,
    body: CaregiverContactsIn,
    actor: User,
    request: Request | None = None,
) -> CaregiverOut:
    """By an operator. The email is also the login: both change together."""
    email = str(body.email).lower()
    place = _place_columns(session, body.municipality_code, body.address)
    caregiver, _ = _locked(session, Caregiver.id == caregiver_id)
    if email != caregiver.email.lower() and email_taken(session, email):
        raise CaregiverConflictError("email already registered")
    values = {"phone": body.phone, **place, "max_distance_km": body.max_distance_km}
    if email != caregiver.email.lower():
        values["email"] = email
    changed = _apply(caregiver, values)
    if "email" in changed and caregiver.user_id is not None:
        session.get_one(User, caregiver.user_id).email = email
    try:
        _commit_change(session, caregiver, changed, actor, request)
    except IntegrityError:
        session.rollback()
        raise CaregiverConflictError("email already registered") from None
    row = session.execute(CAREGIVER_PROFILE.where(Caregiver.id == caregiver_id)).one()
    return caregiver_out(session, *row)


def confirm_skills(
    session: Session, caregiver_id: uuid.UUID, actor: User, request: Request | None = None
) -> CaregiverOut:
    """The operator has looked at the skills changed by the caregiver. Repeating it is harmless."""
    caregiver, municipality_name = _locked(session, Caregiver.id == caregiver_id)
    if caregiver.skills_changed_at is not None:
        caregiver.skills_changed_at = None
        audit(session, actor, "caregiver.skills_checked", "caregiver", str(caregiver.id), request)
    result = caregiver_out(session, caregiver, municipality_name)
    session.commit()
    return result
