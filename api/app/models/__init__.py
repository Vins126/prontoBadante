"""All ORM models. Import from here so Alembic sees every table."""

from app.models.base import Base
from app.models.caregivers import (
    Availability,
    Caregiver,
    CaregiverLanguage,
    CaregiverSkill,
    Qualification,
    QualificationDocument,
)
from app.models.geo import Municipality
from app.models.matching import Match, MatchCandidate, MatchScore, PastOutcome, ScoringWeights
from app.models.ops import AuditLog, Job, LlmCall
from app.models.requests import (
    CallbackRequest,
    CareRecipient,
    CareRequest,
    PhoneDraft,
    Requester,
    RequestNote,
)
from app.models.users import RememberedDevice, User

__all__ = [
    "AuditLog",
    "Availability",
    "Base",
    "CallbackRequest",
    "CareRecipient",
    "CareRequest",
    "Caregiver",
    "CaregiverLanguage",
    "CaregiverSkill",
    "Job",
    "LlmCall",
    "Match",
    "MatchCandidate",
    "MatchScore",
    "Municipality",
    "PastOutcome",
    "PhoneDraft",
    "Qualification",
    "QualificationDocument",
    "RememberedDevice",
    "RequestNote",
    "Requester",
    "ScoringWeights",
    "User",
]
