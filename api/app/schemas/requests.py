import uuid
from datetime import datetime

from pydantic import EmailStr, Field

from app.models.enums import (
    AvailabilityType,
    Diet,
    FunctionalNeed,
    Gender,
    Relationship,
    RequestStatus,
)
from app.schemas.common import (
    ApiModel,
    FormInput,
    IstatCode,
    LanguageCode,
    Period,
    PersonName,
    Schedule,
)


class RequesterIn(ApiModel):
    first_name: PersonName
    last_name: PersonName
    email: EmailStr
    phone: str | None = Field(None, pattern=r"^\+?[0-9 ]{6,20}$")
    relationship_to_recipient: Relationship
    prefers_phone_call: bool = False


class CareRecipientIn(ApiModel):
    first_name: PersonName
    birth_year: int = Field(ge=1900, le=2010)
    municipality_code: IstatCode
    functional_needs: list[FunctionalNeed] = Field(min_length=1)
    languages: list[LanguageCode] = Field(min_length=1)
    diet: list[Diet] = []
    cooking_habits: str | None = Field(None, max_length=500)
    religious_practices_to_respect: str | None = Field(None, max_length=500)
    pets_at_home: bool = False
    smoking_ok: bool = False


class CareRequestIn(FormInput):
    """The guided family form (one question per screen in the UI)."""

    requester: RequesterIn
    care_recipient: CareRecipientIn
    care_type: AvailabilityType
    schedule: Schedule
    period: Period = Field(description="Start must be today or later in Europe/Rome.")
    private_room_available: bool | None = None
    needs_driver: bool = False
    intimate_care_gender_preference: Gender | None = None
    free_text: str | None = Field(None, max_length=2000)
    consent_health_data: bool = Field(description="Art. 9 GDPR declaration, must be true")


class CareRequestCreated(ApiModel):
    id: uuid.UUID
    status: RequestStatus
    message_it: str = "Richiesta ricevuta. Ti abbiamo inviato un link personale via email."


class CareRequestSummary(ApiModel):
    id: uuid.UUID
    status: RequestStatus
    care_type: AvailabilityType
    municipality_code: IstatCode
    municipality_name: str
    prefers_phone_call: bool
    created_at: datetime
    assigned_operator_id: uuid.UUID | None


class CareRequestOut(ApiModel):
    id: uuid.UUID
    status: RequestStatus
    requester: RequesterIn
    care_recipient: CareRecipientIn
    municipality_name: str
    care_type: AvailabilityType
    schedule: Schedule
    period: Period
    private_room_available: bool | None
    needs_driver: bool
    intimate_care_gender_preference: Gender | None
    free_text: str | None
    consent_declared_at: datetime
    consent_confirmed_at: datetime | None
    created_at: datetime


class FamilyRequestView(ApiModel):
    """What the family sees: status only, no other people's data."""

    id: uuid.UUID
    status: RequestStatus
    status_label_it: str
    updated_at: datetime


class MagicLinkIn(ApiModel):
    email: EmailStr


class FamilySessionIn(ApiModel):
    token: str


class OtpVerifyIn(ApiModel):
    code: str = Field(pattern=r"^\d{6}$")
