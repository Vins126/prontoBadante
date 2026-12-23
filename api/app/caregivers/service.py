"""Caregiver application and own-profile service (spec B1).

The router stays thin: validation and persistence live here so the synthetic
loader can reuse the same application-to-ORM mapping as the public endpoint.
"""

import uuid
from datetime import UTC, date, datetime, time
from zoneinfo import ZoneInfo

from argon2 import PasswordHasher
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.addresses import address_columns, address_of
from app.audit import ip_or_none
from app.config import get_settings
from app.geocoding import is_near_municipality
from app.matching.commitments import commitments_of, update_status
from app.matching.scores import is_main_qualification
from app.models import (
    AuditLog,
    Availability,
    Caregiver,
    CaregiverLanguage,
    CaregiverSkill,
    Municipality,
    Qualification,
    User,
)
from app.models.enums import AvailabilityType, CaregiverStatus, Role
from app.notices import Notice, tell_caregiver
from app.schemas.caregivers import (
    AvailabilityIn,
    AvailabilityOut,
    CaregiverApplicationIn,
    CaregiverOut,
    CaregiverSummary,
    CommitmentOut,
    DocumentOut,
    LanguageIn,
    QualificationOut,
    SkillIn,
)
from app.schemas.common import Period, Schedule

CAREGIVER_WITH_MUNICIPALITY = select(Caregiver, Municipality.name).join(Municipality)
CAREGIVER_PROFILE = CAREGIVER_WITH_MUNICIPALITY.options(
    selectinload(Caregiver.languages),
    selectinload(Caregiver.skills),
    selectinload(Caregiver.qualifications),
    selectinload(Caregiver.availabilities),
)


class CaregiverValidationError(ValueError):
    """The application or availability payload breaks a B1 rule (HTTP 422)."""


class CaregiverConflictError(ValueError):
    """The application conflicts with an existing account (HTTP 409)."""


class CaregiverNotFoundError(ValueError):
    """The authenticated user has no caregiver profile (HTTP 404)."""


def availability_from_input(item: AvailabilityIn) -> Availability:
    return Availability(
        type=item.type,
        weekdays=item.schedule.weekdays,
        start_time=item.schedule.start_time,
        end_time=item.schedule.end_time,
        available_from=item.period.start,
        available_until=item.period.end,
        min_weeks=item.min_weeks,
        max_weeks=item.max_weeks,
    )


def availability_to_input(availability: Availability) -> AvailabilityIn:
    return AvailabilityIn(
        type=availability.type,
        schedule=Schedule(
            # Older applications could repeat weekdays. Keep their profiles readable.
            weekdays=list(dict.fromkeys(availability.weekdays)),
            start_time=availability.start_time,
            end_time=availability.end_time,
        ),
        period=Period(start=availability.available_from, end=availability.available_until),
        min_weeks=availability.min_weeks,
        max_weeks=availability.max_weeks,
    )


def caregiver_from_application(application: CaregiverApplicationIn) -> Caregiver:
    caregiver = Caregiver(
        first_name=application.first_name,
        last_name=application.last_name,
        birth_date=application.birth_date,
        gender=application.gender,
        email=str(application.email),
        phone=application.phone,
        municipality_code=application.municipality_code,
        **address_columns(application.address),
        max_distance_km=application.max_distance_km,
        has_driving_license=application.has_driving_license,
        has_car=application.has_car,
        ok_with_pets=application.ok_with_pets,
        smoker=application.smoker,
        cooking_styles=application.cooking_styles,
        diets_handled=list(application.diets_handled),
        bio=application.bio,
    )
    caregiver.languages = [
        CaregiverLanguage(language=item.language, level=item.level)
        for item in application.languages
    ]
    caregiver.skills = [
        CaregiverSkill(skill=item.skill, years_experience=item.years_experience)
        for item in application.skills
    ]
    caregiver.qualifications = [
        Qualification(
            type=item.type,
            title=item.title,
            issuer=item.issuer,
            issued_on=item.issued_on,
            expires_on=item.expires_on,
        )
        for item in application.qualifications
    ]
    caregiver.availabilities = [
        availability_from_input(item) for item in application.availabilities
    ]
    return caregiver


def validate_availability(item: AvailabilityIn) -> None:
    if item.type is AvailabilityType.LIVE_IN and item.schedule.end_time is not None:
        raise CaregiverValidationError("live_in availability must not have end_time")
    if item.type is not AvailabilityType.LIVE_IN and item.schedule.end_time is None:
        raise CaregiverValidationError("non-live-in availability must have end_time")
    if item.type is not AvailabilityType.LIVE_IN:
        # Without a start the matching would read the slot as "any hour".
        if item.schedule.start_time is None:
            raise CaregiverValidationError("non-live-in availability must have start_time")
        if item.schedule.start_time == item.schedule.end_time:
            raise CaregiverValidationError("start_time and end_time must differ")
    if item.period.end is not None and item.period.end < item.period.start:
        raise CaregiverValidationError("available_until must not be before available_from")
    if (
        item.min_weeks is not None
        and item.max_weeks is not None
        and item.max_weeks < item.min_weeks
    ):
        raise CaregiverValidationError("max_weeks must not be less than min_weeks")


def validate_availabilities(items: list[AvailabilityIn]) -> None:
    for item in items:
        validate_availability(item)


def allows_activation(qualification: Qualification) -> bool:
    """One of these is enough for the caregiver to become active today (Italian date)."""
    return is_main_qualification(qualification, datetime.now(ZoneInfo("Europe/Rome")).date())


def _age_on(birth_date: date, on: date) -> int:
    years = on.year - birth_date.year
    if (on.month, on.day) < (birth_date.month, birth_date.day):
        years -= 1
    return years


def validate_languages_and_skills(languages: list[LanguageIn], skills: list[SkillIn]) -> None:
    if len({item.language for item in languages}) != len(languages):
        raise CaregiverValidationError("languages must not contain duplicates")
    if len({item.skill for item in skills}) != len(skills):
        raise CaregiverValidationError("skills must not contain duplicates")


def validate_application(application: CaregiverApplicationIn) -> None:
    if not application.privacy_accepted:
        raise CaregiverValidationError("privacy_accepted must be true")
    today = datetime.now(ZoneInfo("Europe/Rome")).date()
    if _age_on(application.birth_date, today) < 18:
        raise CaregiverValidationError("caregiver must be at least 18 years old")
    validate_languages_and_skills(application.languages, application.skills)
    validate_availabilities(application.availabilities)


def email_taken(session: Session, email: str) -> bool:
    stmt = select(User.id).where(func.lower(User.email) == email)
    return session.scalar(stmt) is not None


def create_application(
    session: Session, application: CaregiverApplicationIn, client_ip: str | None = None
) -> CaregiverSummary:
    validate_application(application)
    email = str(application.email).lower()
    if email_taken(session, email):
        raise CaregiverConflictError("email already registered")
    municipality = session.get(Municipality, application.municipality_code)
    if municipality is None:
        raise CaregiverValidationError("unknown municipality_code")
    address = application.address
    if address and not is_near_municipality(municipality.istat_code, address.lat, address.lon):
        raise CaregiverValidationError("address is not in the municipality")

    user = User(
        id=uuid.uuid4(),
        email=email,
        password_hash=PasswordHasher().hash(application.password),
        role=Role.CAREGIVER,
        full_name=f"{application.first_name} {application.last_name}"[:120],
    )
    caregiver = caregiver_from_application(application)
    caregiver.id = uuid.uuid4()
    caregiver.user_id = user.id
    caregiver.email = email
    caregiver.status = CaregiverStatus.CANDIDATE
    caregiver.privacy_accepted_at = datetime.now(UTC)
    try:
        # No ORM relationship links User and Caregiver, so flush the user first:
        # otherwise the caregiver insert can run before its user_id exists.
        session.add(user)
        session.flush()
        session.add(caregiver)
        session.add(
            AuditLog(
                actor_user_id=user.id,
                actor_kind="user",
                action="caregiver.applied",
                entity_type="caregiver",
                entity_id=str(caregiver.id),
                ip=ip_or_none(client_ip),
            )
        )
        tell_caregiver(session, caregiver.id, Notice.APPLICATION_RECEIVED)
        session.commit()
    except IntegrityError:
        session.rollback()
        if email_taken(session, email):
            raise CaregiverConflictError("email already registered") from None
        raise
    session.refresh(caregiver)
    return caregiver_summary(caregiver, municipality.name)


def get_own_caregiver(session: Session, user: User) -> tuple[Caregiver, str]:
    row = session.execute(CAREGIVER_PROFILE.where(Caregiver.user_id == user.id)).one_or_none()
    if row is None:
        raise CaregiverNotFoundError("caregiver profile not found")
    caregiver, municipality_name = row
    return caregiver, municipality_name


def caregiver_summary(caregiver: Caregiver, municipality_name: str) -> CaregiverSummary:
    return CaregiverSummary(
        id=caregiver.id,
        first_name=caregiver.first_name,
        last_name=caregiver.last_name,
        municipality_code=caregiver.municipality_code,
        municipality_name=municipality_name,
        status=caregiver.status,
        skills_changed_at=caregiver.skills_changed_at,
        created_at=caregiver.created_at,
    )


def qualification_out(item: Qualification) -> QualificationOut:
    return QualificationOut(
        id=item.id,
        type=item.type,
        title=item.title,
        issuer=item.issuer,
        issued_on=item.issued_on,
        expires_on=item.expires_on,
        verified_at=item.verified_at,
        allows_activation=allows_activation(item),
        document=item.document and DocumentOut.model_validate(item.document),
        accepts_document=item.verified_at is None and bool(get_settings().document_scanner),
    )


def caregiver_out(session: Session, caregiver: Caregiver, municipality_name: str) -> CaregiverOut:
    availabilities = sorted(
        caregiver.availabilities,
        key=lambda item: (
            item.available_from,
            item.type.value,
            item.start_time or time.min,
            item.end_time or time.min,
        ),
    )
    return CaregiverOut(
        **caregiver_summary(caregiver, municipality_name).model_dump(),
        birth_date=caregiver.birth_date,
        gender=caregiver.gender,
        email=caregiver.email,
        phone=caregiver.phone,
        max_distance_km=caregiver.max_distance_km,
        address=address_of(caregiver),
        has_driving_license=caregiver.has_driving_license,
        has_car=caregiver.has_car,
        ok_with_pets=caregiver.ok_with_pets,
        smoker=caregiver.smoker,
        ccnl_level=caregiver.ccnl_level,
        cooking_styles=list(caregiver.cooking_styles),
        diets_handled=list(caregiver.diets_handled),
        bio=caregiver.bio,
        languages=[
            LanguageIn(language=item.language, level=item.level)
            for item in sorted(caregiver.languages, key=lambda language: language.language)
        ],
        skills=[
            SkillIn(skill=item.skill, years_experience=item.years_experience)
            for item in sorted(caregiver.skills, key=lambda skill: skill.skill.value)
        ],
        qualifications=[
            qualification_out(item)
            for item in sorted(
                caregiver.qualifications,
                key=lambda qualification: (
                    qualification.issued_on,
                    qualification.type.value,
                    qualification.issuer,
                ),
            )
        ],
        availabilities=[
            AvailabilityOut(id=item.id, **availability_to_input(item).model_dump())
            for item in availabilities
        ],
        commitments=[
            CommitmentOut(
                care_type=item.care_type,
                schedule=Schedule(
                    weekdays=sorted(item.weekdays),
                    start_time=item.start_time,
                    end_time=item.end_time,
                ),
                period=Period(start=item.start_date, end=item.end_date),
            )
            for item in commitments_of(session, [caregiver.id]).get(caregiver.id, ())
        ],
        review_note=caregiver.review_note,
    )


def replace_availabilities(
    session: Session, user: User, items: list[AvailabilityIn], client_ip: str | None = None
) -> list[AvailabilityIn]:
    validate_availabilities(items)
    caregiver, _ = get_own_caregiver(session, user)
    saved = [availability_from_input(item) for item in items]
    session.refresh(caregiver, ["status"], with_for_update=True)
    caregiver.availabilities = saved
    if commitments_of(session, [caregiver.id]):
        update_status(session, caregiver)
    session.add(
        AuditLog(
            actor_user_id=user.id,
            actor_kind="user",
            action="caregiver.updated",
            entity_type="caregiver",
            entity_id=str(caregiver.id),
            ip=ip_or_none(client_ip),
            details={"fields": ["availabilities"]},
        )
    )
    session.commit()
    return [availability_to_input(item) for item in saved]
