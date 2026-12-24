import uuid
from datetime import date, datetime
from enum import StrEnum
from typing import Literal

from pydantic import EmailStr, Field, field_validator

from app.matching.criteria import HardFilter
from app.models.enums import (
    AvailabilityType,
    CloseReason,
    ContactChannel,
    Diet,
    FunctionalNeed,
    Gender,
    Relationship,
    ReplacementType,
    RequestStatus,
)
from app.schemas.caregivers import AvailabilityIn
from app.schemas.common import (
    AddressIn,
    ApiModel,
    FormInput,
    IstatCode,
    LanguageCode,
    Page,
    Period,
    PersonName,
    Schedule,
)
from app.schemas.costs import CostEstimateOut


class RequesterIn(ApiModel):
    first_name: PersonName
    last_name: PersonName
    email: EmailStr
    phone: str | None = Field(None, pattern=r"^\+?[0-9 ]{6,20}$")
    relationship_to_recipient: Relationship
    prefers_phone_call: bool = False


class CallbackIn(FormInput):
    """Only what is needed to call back: nothing about the care needed."""

    first_name: PersonName
    phone: str = Field(pattern=r"^\+?[0-9 ]{6,20}$")

    @field_validator("phone")
    @classmethod
    def _enough_digits(cls, value: str) -> str:
        if sum(char.isdigit() for char in value) < 6:
            raise ValueError("invalid phone")
        return value


class CallbackOut(ApiModel):
    id: uuid.UUID
    first_name: str
    phone: str
    created_at: datetime


class CareRecipientIn(ApiModel):
    first_name: PersonName
    birth_year: int = Field(ge=1900, le=2010)
    municipality_code: IstatCode
    address: AddressIn | None = Field(None, description="Empty: municipality only")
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
    requester_name: str
    care_recipient_first_name: str
    start_date: date
    family_accepted: bool = Field(description="A yes from the family's page, to be confirmed")
    created_at: datetime
    assigned_operator_id: uuid.UUID | None


class RequestGroup(StrEnum):
    """The operator's queue, by what to do next. Not stored: computed from the status."""

    TO_CALL = "to_call"
    TO_MATCH = "to_match"
    TO_CHOOSE = "to_choose"
    WAITING_FAMILY = "waiting_family"
    CLOSED = "closed"


REQUEST_GROUPS: dict[RequestGroup, tuple[RequestStatus, ...]] = {
    RequestGroup.TO_CALL: (RequestStatus.SUBMITTED,),
    RequestGroup.TO_MATCH: (RequestStatus.IN_REVIEW, RequestStatus.MATCHING),
    RequestGroup.TO_CHOOSE: (RequestStatus.PROPOSED,),
    RequestGroup.WAITING_FAMILY: (RequestStatus.OUTCOME_SENT,),
    RequestGroup.CLOSED: (RequestStatus.PLACED, RequestStatus.CLOSED, RequestStatus.CANCELLED),
}


class RequestGroupCounts(ApiModel):
    to_call: int
    to_match: int
    to_choose: int
    waiting_family: int
    closed: int


class CareRequestQueue(Page[CareRequestSummary]):
    counts: RequestGroupCounts = Field(
        description="Requests in each group that match the search, whatever group is listed"
    )


class ReplacementIn(ApiModel):
    type: ReplacementType
    period: Period = Field(description="Agreed again with the family. Temporary: with an end")


class ReplacementOut(ApiModel):
    id: uuid.UUID
    status: RequestStatus
    type: ReplacementType
    start: date
    end: date | None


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
    can_be_replaced: bool = Field(description="A caregiver was placed: she can have a replacement")
    replaces_request_id: uuid.UUID | None
    replacement_type: ReplacementType | None
    replacements: list[ReplacementOut] = Field(description="Requests that replace this one")
    cost: CostEstimateOut | None = Field(description="Indicative, with the official minimum pay")


class DiaryEntry(ApiModel):
    at: datetime
    action: str = Field(description="As in the access log; `request.note_added` for a note")
    actor_kind: str
    actor_name: str | None
    value: str | None = Field(None, description="Channel, reason, answer or how it goes")
    person: str | None = Field(None, description="The caregiver, or the new operator")
    note_id: uuid.UUID | None = None
    author_id: uuid.UUID | None = None
    text: str | None = Field(None, description="Of a note")


class OperatorOut(ApiModel):
    id: uuid.UUID
    full_name: str


class RequestDiaryOut(ApiModel):
    assigned_operator_id: uuid.UUID | None
    operators: list[OperatorOut] = Field(description="Who can take the request")
    entries: list[DiaryEntry] = Field(description="Oldest first")


class NoteIn(FormInput):
    text: str = Field(min_length=1, max_length=2000, pattern=r"\S")


class AssignIn(ApiModel):
    operator_id: uuid.UUID


class DifferenceOut(ApiModel):
    """One requirement the caregiver does not meet: what was asked, what they offer."""

    filter: HardFilter
    requested_it: str
    offered_it: str
    health_related: bool = Field(description="Reveals a care need: never write it in an email")


class CheckOut(ApiModel):
    filter: HardFilter
    passed: bool
    requested_it: str
    offered_it: str


class WhyNotReason(StrEnum):
    """Why a caregiver is not proposed, or that she is. Computed, never stored."""

    PROPOSED = "proposed"
    DECLINED = "declined"  # the family already said no
    REPLACED = "replaced"  # she already worked for them: this request replaces her
    REQUIREMENTS = "requirements"  # at least one hard filter failed
    RANKED_LOWER = "ranked_lower"
    NOT_JUDGED = "not_judged"  # passed the filters, beyond the ones the AI reads
    NOT_THEN = "not_then"  # she fits today, she was not in the last search
    NOT_SEARCHED = "not_searched"


class WhyNotOut(ApiModel):
    caregiver_id: uuid.UUID
    caregiver_name: str
    reason: WhyNotReason
    place: int | None = Field(description="In the last search")
    judged: int | None = Field(description="How many the last search compared")
    percent: float | None
    checks: list[CheckOut] = Field(description="Every hard filter, on the data of today")


class AlternativeOut(ApiModel):
    caregiver_id: uuid.UUID
    caregiver_display_name: str
    caregiver_first_name: str
    distance_km: float
    differences: list[DifferenceOut] = Field(min_length=1)


class FamilyContactOut(ApiModel):
    channel: ContactChannel
    contacted_at: datetime


class AlternativesOut(ApiModel):
    """Active caregivers closest to a request, computed by code on the current data."""

    matching_now: int = Field(ge=0, description="Caregivers who meet every requirement now")
    alternatives: list[AlternativeOut] = Field(max_length=3)
    last_contact: FamilyContactOut | None


class FamilyContactIn(FormInput):
    channel: ContactChannel
    message_it: str | None = Field(
        None, max_length=4000, description="Text of the email; required for `email` only"
    )


class CareRequestTermsIn(FormInput):
    """What the family can agree to change. Care needs and contacts are not editable here."""

    care_type: AvailabilityType
    schedule: Schedule
    period: Period
    private_room_available: bool | None
    needs_driver: bool
    pets_at_home: bool
    smoking_ok: bool


class CloseRequestIn(FormInput):
    reason: CloseReason


class FamilyCancelIn(FormInput):
    """The reasons a family can give; the others are for the operator."""

    reason: Literal[
        CloseReason.NO_LONGER_NEEDED,
        CloseReason.FOUND_ELSEWHERE,
        CloseReason.CONSENT_WITHDRAWN,
    ]


class FamilyRequestView(ApiModel):
    """What the family sees: status only, no other people's data."""

    id: uuid.UUID
    status: RequestStatus
    status_label_it: str
    updated_at: datetime


class FamilyProposalOut(ApiModel):
    """The proposed caregiver, only after the one-time code: first name, no contacts."""

    caregiver_first_name: str
    availabilities: list[AvailabilityIn]
    operator_note: str | None
    accepted_at: datetime | None = Field(
        description="The family already said yes: an operator calls to confirm"
    )
    cost: CostEstimateOut | None = Field(
        default=None, description="Indicative, with the official minimum pay"
    )


class FamilyAnswerIn(ApiModel):
    answer: Literal["accepted", "declined"]


class MagicLinkIn(ApiModel):
    email: EmailStr


class FamilySessionIn(ApiModel):
    token: str


class OtpVerifyIn(ApiModel):
    code: str = Field(pattern=r"^\d{6}$")
