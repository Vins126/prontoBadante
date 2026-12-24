import uuid
from datetime import datetime

from pydantic import EmailStr, Field

from app.models.enums import Role
from app.schemas.common import MAX_PASSWORD_LENGTH, ApiModel, FormInput


class LoginIn(FormInput):
    email: EmailStr
    password: str = Field(min_length=8, max_length=MAX_PASSWORD_LENGTH)


class PasswordResetIn(FormInput):
    email: EmailStr


class NewPasswordIn(FormInput):
    token: str = Field(max_length=200, description="From the link in the email")
    password: str = Field(min_length=12, max_length=MAX_PASSWORD_LENGTH)


class LoginOut(ApiModel):
    requires_totp: bool
    challenge_token: str | None = Field(None, description="Pass to /auth/totp/verify")


class TotpVerifyIn(ApiModel):
    challenge_token: str
    code: str = Field(pattern=r"^\d{6}$")
    remember_device: bool = Field(
        False, description="Skip the code on this browser for 30 days. The password is always asked"
    )


class TotpSetupOut(ApiModel):
    otpauth_uri: str


class MeOut(ApiModel):
    id: uuid.UUID
    email: EmailStr
    full_name: str
    role: Role
    totp_enabled: bool


class EmailNotices(ApiModel):
    """The emails about work: new requests, answers of caregivers, failed searches."""

    enabled: bool


class DeviceOut(ApiModel):
    id: uuid.UUID
    label: str = Field(description="Browser and system, e.g. Safari su Mac")
    created_at: datetime
    last_used_at: datetime
    expires_at: datetime
    current: bool = Field(description="The browser that is asking")
