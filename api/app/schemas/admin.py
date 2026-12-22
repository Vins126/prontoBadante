import uuid
from datetime import datetime
from decimal import Decimal

from pydantic import EmailStr, Field

from app.matching.criteria import SoftCriterion
from app.models.enums import LlmPurpose, Role
from app.schemas.common import ApiModel


class WeightsOut(ApiModel):
    version: int
    weights: dict[SoftCriterion, float]
    created_at: datetime


class WeightsIn(ApiModel):
    weights: dict[SoftCriterion, float] = Field(description="Non-negative, must sum to 1")


class UserCreateIn(ApiModel):
    email: EmailStr
    full_name: str
    role: Role
    password: str = Field(min_length=12)


class UserActiveIn(ApiModel):
    is_active: bool


class UserOut(ApiModel):
    id: uuid.UUID
    email: EmailStr
    full_name: str
    role: Role
    is_active: bool
    totp_enabled: bool


class DashboardOut(ApiModel):
    caregivers_by_status: dict[str, int]
    requests_by_status: dict[str, int]
    matches_last_30d: int
    acceptance_rate: float | None
    llm_cost_usd_last_30d: Decimal
    avg_match_latency_s: float | None


class AuditEntryOut(ApiModel):
    id: int
    at: datetime
    actor_user_id: uuid.UUID | None
    actor_name: str | None = Field(description="Empty for families, the system, erased accounts")
    actor_kind: str
    action: str
    entity_type: str
    entity_id: str | None


class LlmCallOut(ApiModel):
    id: uuid.UUID
    created_at: datetime
    match_id: uuid.UUID | None
    purpose: LlmPurpose
    model: str
    prompt_version: str
    input_tokens: int | None
    output_tokens: int | None
    cost_usd: Decimal | None
    latency_ms: int | None
    success: bool


class PersonalDataOut(ApiModel):
    """Everything held on one person. Never cached, never written in the audit log."""

    generated_at: datetime
    data: dict[str, list[dict[str, object]]] = Field(description="By table, as stored")
    summary: str = Field(description="The same in Italian, as plain text")
    texts_to_read: list[str] = Field(
        description="Free texts to read before giving the copy: they can name other people"
    )
    other_request_ids: list[uuid.UUID] = Field(
        description="Other requests sent with the same email address: each has its own copy"
    )
