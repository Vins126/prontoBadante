"""What the phone line understood. Every answer can be missing: the operator completes it."""

import uuid
from datetime import date, datetime, time

from pydantic import Field

from app.models.enums import AvailabilityType, FunctionalNeed, Relationship
from app.schemas.common import ApiModel, IstatCode, PersonName, Weekday


class PhoneAnswers(ApiModel):
    """Confirmed one by one by the caller. Never a request by itself."""

    requester_first_name: PersonName | None = None
    relationship_to_recipient: Relationship | None = None
    recipient_first_name: PersonName | None = None
    birth_year: int | None = Field(None, ge=1900, le=2010)
    municipality_code: IstatCode | None = None
    functional_needs: list[FunctionalNeed] = []
    care_type: AvailabilityType | None = None
    weekdays: list[Weekday] = []
    start_time: time | None = None
    end_time: time | None = None
    private_room_available: bool | None = None
    start_date: date | None = None


class PhoneDraftSummary(ApiModel):
    id: uuid.UUID
    first_name: str | None
    phone: str
    created_at: datetime


class PhoneDraftOut(PhoneDraftSummary):
    answers: PhoneAnswers
    municipality_name: str | None
    municipality_province: str | None
    consent_declared_at: datetime = Field(description="The yes given by voice, to be confirmed")
