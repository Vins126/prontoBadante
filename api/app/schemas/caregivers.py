import uuid
from datetime import date, datetime

from pydantic import EmailStr, Field

from app.models.enums import (
    AvailabilityType,
    CaregiverStatus,
    CcnlLevel,
    Diet,
    Gender,
    LanguageLevel,
    QualificationType,
    Skill,
)
from app.schemas.common import ApiModel, IstatCode, LanguageCode, Period, Schedule


class LanguageIn(ApiModel):
    language: LanguageCode
    level: LanguageLevel


class SkillIn(ApiModel):
    skill: Skill
    years_experience: int = Field(ge=0, le=60)


class QualificationIn(ApiModel):
    type: QualificationType
    title: str | None = None
    issuer: str
    issued_on: date
    expires_on: date | None = None


class QualificationOut(QualificationIn):
    id: uuid.UUID
    verified_at: datetime | None


class AvailabilityIn(ApiModel):
    type: AvailabilityType
    schedule: Schedule
    period: Period
    min_weeks: int | None = Field(None, ge=1)
    max_weeks: int | None = Field(None, ge=1)


class AvailabilityOut(AvailabilityIn):
    id: uuid.UUID


class CaregiverApplicationIn(ApiModel):
    """Public sign-up form of a caregiver (creates an account + a `candidate` profile)."""

    first_name: str = Field(min_length=1, max_length=80)
    last_name: str = Field(min_length=1, max_length=80)
    birth_date: date
    gender: Gender
    email: EmailStr
    phone: str = Field(pattern=r"^\+?[0-9 ]{6,20}$")
    password: str = Field(min_length=12)
    municipality_code: IstatCode
    max_distance_km: int = Field(20, ge=0, le=300)
    has_driving_license: bool = False
    has_car: bool = False
    ok_with_pets: bool = True
    smoker: bool = False
    cooking_styles: list[str] = []
    diets_handled: list[Diet] = []
    bio: str | None = Field(None, max_length=2000)
    languages: list[LanguageIn] = Field(min_length=1)
    skills: list[SkillIn] = []
    qualifications: list[QualificationIn] = []
    availabilities: list[AvailabilityIn] = Field(min_length=1)
    privacy_accepted: bool = Field(description="Must be true")


class CaregiverSummary(ApiModel):
    id: uuid.UUID
    first_name: str
    last_name: str
    municipality_code: IstatCode
    status: CaregiverStatus
    created_at: datetime


class CaregiverOut(CaregiverSummary):
    birth_date: date
    gender: Gender
    email: EmailStr
    phone: str
    max_distance_km: int
    has_driving_license: bool
    has_car: bool
    ok_with_pets: bool
    smoker: bool
    ccnl_level: CcnlLevel | None
    cooking_styles: list[str]
    diets_handled: list[Diet]
    bio: str | None
    languages: list[LanguageIn]
    skills: list[SkillIn]
    qualifications: list[QualificationOut]
    availabilities: list[AvailabilityOut]
    review_note: str | None


class CaregiverReviewIn(ApiModel):
    decision: CaregiverStatus = Field(description="active | rejected | suspended")
    ccnl_level: CcnlLevel | None = None
    note: str | None = None
