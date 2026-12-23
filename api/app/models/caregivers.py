"""Caregivers (badanti): profile, languages, qualifications, skills, availability."""

import uuid
from datetime import date, datetime, time

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    LargeBinary,
    SmallInteger,
    String,
    Text,
    Time,
)
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, created_at, enum_array, str_enum, updated_at, uuid_pk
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
from app.models.geo import AddressMixin


class Caregiver(AddressMixin, Base):
    __tablename__ = "caregivers"

    id: Mapped[uuid.UUID] = uuid_pk()
    user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"), unique=True)
    first_name: Mapped[str] = mapped_column(String(80))
    last_name: Mapped[str] = mapped_column(String(80))
    birth_date: Mapped[date] = mapped_column(Date)
    gender: Mapped[Gender] = mapped_column(str_enum(Gender, "gender"))
    email: Mapped[str] = mapped_column(String(254))
    phone: Mapped[str] = mapped_column(String(32))
    municipality_code: Mapped[str] = mapped_column(ForeignKey("municipalities.istat_code"))
    max_distance_km: Mapped[int] = mapped_column(SmallInteger, default=20)
    has_driving_license: Mapped[bool] = mapped_column(Boolean, default=False)
    has_car: Mapped[bool] = mapped_column(Boolean, default=False)
    ok_with_pets: Mapped[bool] = mapped_column(Boolean, default=True)
    smoker: Mapped[bool] = mapped_column(Boolean, default=False)
    ccnl_level: Mapped[CcnlLevel | None] = mapped_column(str_enum(CcnlLevel, "ccnl_level"))
    cooking_styles: Mapped[list[str]] = mapped_column(ARRAY(String(40)), default=list)
    diets_handled: Mapped[list[Diet]] = mapped_column(enum_array(Diet), default=list)
    bio: Mapped[str | None] = mapped_column(Text)  # free text, goes to the LLM without PII
    status: Mapped[CaregiverStatus] = mapped_column(
        str_enum(CaregiverStatus, "caregiver_status"), default=CaregiverStatus.CANDIDATE, index=True
    )
    reviewed_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    review_note: Mapped[str | None] = mapped_column(Text)
    # Set when an approved caregiver changes her skills, cleared when an operator has checked them.
    skills_changed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # GDPR: when the caregiver accepted the privacy notice (set by the application endpoint).
    privacy_accepted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = created_at()
    updated_at: Mapped[datetime] = updated_at()

    languages: Mapped[list["CaregiverLanguage"]] = relationship(
        back_populates="caregiver", cascade="all, delete-orphan"
    )
    qualifications: Mapped[list["Qualification"]] = relationship(
        back_populates="caregiver", cascade="all, delete-orphan"
    )
    skills: Mapped[list["CaregiverSkill"]] = relationship(
        back_populates="caregiver", cascade="all, delete-orphan"
    )
    availabilities: Mapped[list["Availability"]] = relationship(
        back_populates="caregiver", cascade="all, delete-orphan"
    )

    __table_args__ = (
        CheckConstraint("max_distance_km BETWEEN 0 AND 300", name="max_distance_range"),
    )


class CaregiverLanguage(Base):
    __tablename__ = "caregiver_languages"

    caregiver_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("caregivers.id", ondelete="CASCADE"), primary_key=True
    )
    language: Mapped[str] = mapped_column(String(2), primary_key=True)  # ISO 639-1
    level: Mapped[LanguageLevel] = mapped_column(str_enum(LanguageLevel, "language_level"))

    caregiver: Mapped[Caregiver] = relationship(back_populates="languages")


class Qualification(Base):
    __tablename__ = "qualifications"

    id: Mapped[uuid.UUID] = uuid_pk()
    caregiver_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("caregivers.id", ondelete="CASCADE"), index=True
    )
    type: Mapped[QualificationType] = mapped_column(
        str_enum(QualificationType, "qualification_type")
    )
    title: Mapped[str | None] = mapped_column(String(200))
    issuer: Mapped[str] = mapped_column(String(200))
    issued_on: Mapped[date] = mapped_column(Date)
    expires_on: Mapped[date | None] = mapped_column(Date)
    verified_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    caregiver: Mapped[Caregiver] = relationship(back_populates="qualifications")
    document: Mapped["QualificationDocument | None"] = relationship(
        cascade="all, delete-orphan", passive_deletes=True, lazy="selectin"
    )


class QualificationDocument(Base):
    """The file of a qualification. The bytes are encrypted (`app/caregivers/documents.py`)."""

    __tablename__ = "qualification_documents"

    id: Mapped[uuid.UUID] = uuid_pk()
    qualification_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("qualifications.id", ondelete="CASCADE"), unique=True
    )
    content_type: Mapped[str] = mapped_column(String(40))
    size_bytes: Mapped[int] = mapped_column(Integer)
    # Loaded only when the file is opened, never with the profile.
    content_encrypted: Mapped[bytes] = mapped_column(LargeBinary, deferred=True)
    uploaded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class CaregiverSkill(Base):
    __tablename__ = "caregiver_skills"

    caregiver_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("caregivers.id", ondelete="CASCADE"), primary_key=True
    )
    skill: Mapped[Skill] = mapped_column(str_enum(Skill, "skill"), primary_key=True)
    years_experience: Mapped[int] = mapped_column(SmallInteger, default=0)

    caregiver: Mapped[Caregiver] = relationship(back_populates="skills")


class Availability(Base):
    __tablename__ = "availabilities"

    id: Mapped[uuid.UUID] = uuid_pk()
    caregiver_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("caregivers.id", ondelete="CASCADE"), index=True
    )
    type: Mapped[AvailabilityType] = mapped_column(str_enum(AvailabilityType, "availability_type"))
    weekdays: Mapped[list[int]] = mapped_column(ARRAY(SmallInteger))  # ISO: 1=Mon .. 7=Sun
    start_time: Mapped[time | None] = mapped_column(Time)  # null for live_in
    end_time: Mapped[time | None] = mapped_column(Time)
    available_from: Mapped[date] = mapped_column(Date)
    available_until: Mapped[date | None] = mapped_column(Date)
    min_weeks: Mapped[int | None] = mapped_column(SmallInteger)
    max_weeks: Mapped[int | None] = mapped_column(SmallInteger)

    caregiver: Mapped[Caregiver] = relationship(back_populates="availabilities")
