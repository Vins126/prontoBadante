import uuid
from datetime import date

from app.models.enums import QualificationType
from app.schemas.common import ApiModel


class FollowUpDue(ApiModel):
    """30 days since the family said yes, and nobody asked how it goes."""

    request_id: uuid.UUID
    requester_name: str
    caregiver_name: str
    accepted_on: date


class UnansweredProposal(ApiModel):
    """3 days since the proposal, or since the last call without an answer."""

    request_id: uuid.UUID
    requester_name: str
    last_contact_on: date


class ExpiringQualification(ApiModel):
    """Verified, expired or within 60 days of it, and not renewed yet."""

    caregiver_id: uuid.UUID
    caregiver_name: str
    type: QualificationType
    expires_on: date


class CompatibleCaregivers(ApiModel):
    """The last search found nobody, and now somebody passes the hard filters."""

    request_id: uuid.UUID
    requester_name: str
    caregiver_names: list[str]


class TodoOut(ApiModel):
    compatible_caregivers: list[CompatibleCaregivers]
    follow_ups: list[FollowUpDue]
    unanswered_proposals: list[UnansweredProposal]
    expiring_qualifications: list[ExpiringQualification]
