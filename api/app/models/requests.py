"""Families: requester (who fills the form), care recipient (the elderly person), request."""

import uuid
from datetime import UTC, date, datetime, time
from typing import Any

from sqlalchemy import Boolean, Date, DateTime, ForeignKey, SmallInteger, String, Text, Time
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship, validates

from app.models.base import Base, created_at, enum_array, str_enum, updated_at, uuid_pk
from app.models.enums import (
    AvailabilityType,
    Diet,
    FunctionalNeed,
    Gender,
    Relationship,
    ReplacementType,
    RequestStatus,
)
from app.models.geo import AddressMixin


class Requester(Base):
    __tablename__ = "requesters"

    id: Mapped[uuid.UUID] = uuid_pk()
    first_name: Mapped[str] = mapped_column(String(80))
    last_name: Mapped[str] = mapped_column(String(80))
    email: Mapped[str] = mapped_column(String(254), index=True)
    phone: Mapped[str | None] = mapped_column(String(32))
    relationship_to_recipient: Mapped[Relationship] = mapped_column(
        str_enum(Relationship, "relationship")
    )
    prefers_phone_call: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = created_at()


class CareRecipient(AddressMixin, Base):
    __tablename__ = "care_recipients"

    id: Mapped[uuid.UUID] = uuid_pk()
    requester_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("requesters.id"), index=True)
    first_name: Mapped[str] = mapped_column(String(80))
    birth_year: Mapped[int] = mapped_column(SmallInteger)
    municipality_code: Mapped[str] = mapped_column(ForeignKey("municipalities.istat_code"))
    functional_needs: Mapped[list[FunctionalNeed]] = mapped_column(enum_array(FunctionalNeed))
    languages: Mapped[list[str]] = mapped_column(ARRAY(String(2)))  # ISO 639-1
    diet: Mapped[list[Diet]] = mapped_column(enum_array(Diet), default=list)
    cooking_habits: Mapped[str | None] = mapped_column(Text)
    religious_practices_to_respect: Mapped[str | None] = mapped_column(Text)
    pets_at_home: Mapped[bool] = mapped_column(Boolean, default=False)
    smoking_ok: Mapped[bool] = mapped_column(Boolean, default=False)

    requester: Mapped[Requester] = relationship()


class CareRequest(Base):
    __tablename__ = "care_requests"

    id: Mapped[uuid.UUID] = uuid_pk()
    requester_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("requesters.id"), index=True)
    care_recipient_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("care_recipients.id"))
    status: Mapped[RequestStatus] = mapped_column(
        str_enum(RequestStatus, "request_status"), default=RequestStatus.SUBMITTED, index=True
    )
    care_type: Mapped[AvailabilityType] = mapped_column(str_enum(AvailabilityType, "care_type"))
    weekdays: Mapped[list[int]] = mapped_column(ARRAY(SmallInteger))  # ISO 1..7
    start_time: Mapped[time | None] = mapped_column(Time)
    end_time: Mapped[time | None] = mapped_column(Time)
    start_date: Mapped[date] = mapped_column(Date)
    end_date: Mapped[date | None] = mapped_column(Date)  # null = open-ended
    private_room_available: Mapped[bool | None] = mapped_column(Boolean)  # live-in only
    needs_driver: Mapped[bool] = mapped_column(Boolean, default=False)
    intimate_care_gender_preference: Mapped[Gender | None] = mapped_column(
        str_enum(Gender, "intimate_care_gender")
    )
    free_text: Mapped[str | None] = mapped_column(Text)
    extracted: Mapped[dict[str, object] | None] = mapped_column(JSONB)  # LLM step 1 output
    consent_declared_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    consent_confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    consent_confirmed_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    assigned_operator_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    # Another caregiver for the same needs (#108): app/families/replacement.py.
    replaces_request_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("care_requests.id", ondelete="SET NULL"), index=True
    )
    replacement_type: Mapped[ReplacementType | None] = mapped_column(
        str_enum(ReplacementType, "replacement_type")
    )
    created_at: Mapped[datetime] = created_at()
    updated_at: Mapped[datetime] = updated_at()
    # The 12 months before the erasure start here (app/retention.py). Set with the status.
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    @validates("status")
    def _closing_time(self, _key: str, status: RequestStatus) -> RequestStatus:
        over = status in (RequestStatus.CLOSED, RequestStatus.CANCELLED)
        self.closed_at = (self.closed_at or datetime.now(UTC)) if over else None
        return status

    requester: Mapped[Requester] = relationship()
    care_recipient: Mapped[CareRecipient] = relationship()


class RequestNote(Base):
    """Written by an operator for the colleagues (#107). Never shown to the family or the LLM."""

    __tablename__ = "request_notes"

    id: Mapped[uuid.UUID] = uuid_pk()
    request_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("care_requests.id", ondelete="CASCADE"), index=True
    )
    author_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    text: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = created_at()


class CallbackRequest(Base):
    """Only a first name and a phone, to be called back. Deleted after the call (#59)."""

    __tablename__ = "callback_requests"

    id: Mapped[uuid.UUID] = uuid_pk()
    first_name: Mapped[str] = mapped_column(String(80))
    phone: Mapped[str] = mapped_column(String(24), unique=True)  # canonical: +39...
    created_at: Mapped[datetime] = created_at()


class PhoneDraft(Base):
    """Answers given to the voice assistant (#112). An operator calls before they are a request."""

    __tablename__ = "phone_drafts"

    id: Mapped[uuid.UUID] = uuid_pk()
    phone: Mapped[str] = mapped_column(String(24), unique=True)  # canonical: +39...
    answers: Mapped[dict[str, Any]] = mapped_column(JSONB)  # app/schemas/phone.py
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))  # and the spoken consent
