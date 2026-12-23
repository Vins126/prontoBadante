import uuid
from datetime import date, datetime
from typing import Annotated

from pydantic import EmailStr, Field, ValidationInfo, field_validator
from pydantic_core import PydanticCustomError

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
from app.schemas.common import (
    MAX_PASSWORD_LENGTH,
    AddressIn,
    ApiModel,
    FormInput,
    IstatCode,
    LanguageCode,
    Period,
    PersonName,
    Schedule,
)


class LanguageIn(ApiModel):
    language: LanguageCode
    level: LanguageLevel


class SkillIn(ApiModel):
    skill: Skill
    years_experience: int = Field(ge=0, le=60)


class QualificationBase(ApiModel):
    type: QualificationType
    title: str | None = Field(None, max_length=200)
    issuer: str = Field(max_length=200)
    issued_on: date
    expires_on: date | None = None


class QualificationIn(QualificationBase):
    """If supplied, expires_on must be on or after issued_on."""

    @field_validator("expires_on")
    @classmethod
    def _check_expiry(cls, value: date | None, info: ValidationInfo) -> date | None:
        issued = info.data.get("issued_on")
        if value is not None and issued is not None and value < issued:
            raise PydanticCustomError("invalid_expiry", "expires_on must not be before issued_on")
        return value


class DocumentOut(ApiModel):
    content_type: str
    size_bytes: int
    uploaded_at: datetime


class QualificationOut(QualificationBase):
    id: uuid.UUID
    verified_at: datetime | None
    # Main title, verified and not expired: one is enough for the caregiver to become active.
    allows_activation: bool
    document: DocumentOut | None
    # False once verified, or where the server has no virus scanner.
    accepts_document: bool


class AvailabilityIn(ApiModel):
    type: AvailabilityType
    schedule: Schedule
    period: Period
    min_weeks: int | None = Field(None, ge=1)
    max_weeks: int | None = Field(None, ge=1)


class AvailabilityOut(AvailabilityIn):
    id: uuid.UUID


class CommitmentOut(ApiModel):
    """Hours already given to a family, without anything about the family."""

    care_type: AvailabilityType
    schedule: Schedule
    period: Period


class CaregiverApplicationIn(FormInput):
    """Public sign-up form of a caregiver (creates an account + a `candidate` profile)."""

    first_name: PersonName
    last_name: PersonName
    birth_date: date
    gender: Gender
    email: EmailStr
    phone: str = Field(pattern=r"^\+?[0-9 ]{6,20}$")
    password: str = Field(min_length=12, max_length=MAX_PASSWORD_LENGTH)
    municipality_code: IstatCode
    address: AddressIn | None = Field(None, description="Empty: municipality only")
    max_distance_km: int = Field(20, ge=0, le=300)
    has_driving_license: bool = False
    has_car: bool = False
    ok_with_pets: bool = True
    smoker: bool = False
    cooking_styles: list[Annotated[str, Field(max_length=40)]] = []
    diets_handled: list[Diet] = []
    bio: str | None = Field(None, max_length=2000)
    languages: list[LanguageIn] = Field(min_length=1)
    skills: list[SkillIn] = []
    qualifications: list[QualificationIn] = []
    availabilities: list[AvailabilityIn] = Field(min_length=1)
    privacy_accepted: bool = Field(description="Must be true")


class CaregiverProfileIn(FormInput):
    """What a caregiver changes by herself. Name, birth date and email go through an operator."""

    phone: str = Field(pattern=r"^\+?[0-9 ]{6,20}$")
    municipality_code: IstatCode
    address: AddressIn | None = Field(None, description="Empty: municipality only")
    max_distance_km: int = Field(ge=0, le=300)
    has_driving_license: bool
    has_car: bool
    ok_with_pets: bool
    smoker: bool
    cooking_styles: list[Annotated[str, Field(max_length=40)]]
    diets_handled: list[Diet]
    bio: str | None = Field(None, max_length=2000)
    languages: list[LanguageIn] = Field(min_length=1)
    skills: list[SkillIn]


class CaregiverContactsIn(FormInput):
    """What an operator changes for a caregiver. The email is also her login."""

    email: EmailStr
    phone: str = Field(pattern=r"^\+?[0-9 ]{6,20}$")
    municipality_code: IstatCode
    address: AddressIn | None = Field(None, description="Empty: municipality only")
    max_distance_km: int = Field(ge=0, le=300)


class CaregiverSummary(ApiModel):
    id: uuid.UUID
    first_name: str
    last_name: str
    municipality_code: IstatCode
    municipality_name: str
    status: CaregiverStatus
    skills_changed_at: datetime | None = Field(
        description="Skills changed after the approval, to be checked by an operator"
    )
    created_at: datetime


class CaregiverOut(CaregiverSummary):
    birth_date: date
    gender: Gender
    email: EmailStr
    phone: str
    max_distance_km: int
    address: AddressIn | None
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
    commitments: list[CommitmentOut]
    review_note: str | None


class CaregiverReviewIn(ApiModel):
    decision: CaregiverStatus = Field(description="active | rejected | suspended")
    ccnl_level: CcnlLevel | None = None
    note: str | None = None
