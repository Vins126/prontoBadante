"""Lane A (users, audit) and lane E (dashboard, weights, LLM costs)."""

import hashlib
import uuid
from datetime import date
from typing import Annotated

from argon2 import PasswordHasher
from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from sqlalchemy import ColumnElement, Date, cast, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.admin.service import dashboard_stats, publish_weights, validated_weights
from app.admin.weights_preview import preview_weights
from app.audit import audit
from app.auth import devices
from app.auth.tokens import USER_DISABLED
from app.db import get_session
from app.models import AuditLog, LlmCall, ScoringWeights, User
from app.models.enums import Role
from app.personal_data.erase import erase_caregiver_now, erase_request_now
from app.personal_data.export import export_caregiver, export_request
from app.retention import StillInUseError
from app.routers import PENDING
from app.schemas.admin import (
    AuditEntryOut,
    DashboardOut,
    LlmCallOut,
    PersonalDataOut,
    UserActiveIn,
    UserCreateIn,
    UserOut,
    WeightsIn,
    WeightsOut,
    WeightsPreviewOut,
)
from app.schemas.common import Page
from app.security import AdminUser

# Error details are in English like the rest of the API; the web maps them to Italian (#34).
router = APIRouter(prefix="/admin", tags=["admin"], responses=PENDING)
DbSession = Annotated[Session, Depends(get_session)]
_hasher = PasswordHasher()
_STAFF = (Role.ADMIN, Role.OPERATOR)
_NAME_MAX = 120  # users.full_name column
_PASSWORD_MAX = 128  # same limit as login (#39): a longer password could never log in
_BIGINT_MAX = 2**63 - 1


@router.get("/users")
def list_users(user: AdminUser, session: DbSession) -> list[UserOut]:
    # Staff accounts only: caregiver accounts belong to the caregiver review (lane B).
    users = session.scalars(
        select(User).where(User.role.in_(_STAFF)).order_by(User.created_at, User.email)
    )
    return [UserOut.model_validate(account) for account in users]


@router.post("/users", status_code=201)
def create_user(
    body: UserCreateIn, user: AdminUser, session: DbSession, request: Request
) -> UserOut:
    if body.role not in _STAFF:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "only operator and admin accounts can be created here",
        )
    full_name = body.full_name.strip()
    if not full_name or len(full_name) > _NAME_MAX:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            f"full_name must be 1 to {_NAME_MAX} characters",
        )
    if not body.password.strip():
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "password must not be blank",
        )
    if len(body.password) > _PASSWORD_MAX:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            f"password must be at most {_PASSWORD_MAX} characters",
        )
    # Login compares lower-cased addresses and refuses ambiguous ones: store them lower-cased.
    email = str(body.email).lower()
    duplicate = HTTPException(status.HTTP_409_CONFLICT, "email already registered")
    # The unique index is case-sensitive: serialize concurrent creations of the same address.
    lock_id = int.from_bytes(hashlib.sha256(f"user:{email}".encode()).digest()[:8], signed=True)
    session.execute(select(func.pg_advisory_xact_lock(lock_id)))
    if session.scalar(select(User.id).where(func.lower(User.email) == email).limit(1)):
        raise duplicate
    account = User(
        email=email,
        full_name=full_name,
        role=body.role,
        password_hash=_hasher.hash(body.password),
        is_active=True,
        totp_enabled=False,
    )
    session.add(account)
    try:
        session.flush()
    except IntegrityError:
        raise duplicate from None
    audit(
        session,
        user,
        "admin.user_created",
        "user",
        str(account.id),
        request,
        role=str(account.role),
    )
    session.commit()
    return UserOut.model_validate(account)


def _other_account(session: Session, user_id: uuid.UUID, actor: User) -> User:
    """Locks every admin first: two admins cannot disable each other at the same moment."""
    session.execute(
        select(User.id).where(User.role == Role.ADMIN).order_by(User.id).with_for_update()
    )
    session.refresh(actor)
    if not actor.is_active:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not authenticated")
    account = session.get(User, user_id, with_for_update=True, populate_existing=True)
    if account is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "User not found")
    if account.id == actor.id:
        # So an active admin always remains.
        raise HTTPException(status.HTTP_409_CONFLICT, "another admin has to change this account")
    return account


@router.put("/users/{user_id}/active")
def set_user_active(
    user_id: uuid.UUID, body: UserActiveIn, user: AdminUser, session: DbSession, request: Request
) -> UserOut:
    """A disabled account is out at its next request, and cannot sign in or reset the password."""
    account = _other_account(session, user_id, user)
    if account.is_active != body.is_active:
        account.is_active = body.is_active
        devices.forget(session, account.id)
        action = "admin.user_enabled" if body.is_active else USER_DISABLED
        audit(session, user, action, "user", str(account.id), request)
        session.commit()
    return UserOut.model_validate(account)


@router.post("/users/{user_id}/totp-reset")
def reset_user_totp(
    user_id: uuid.UUID, user: AdminUser, session: DbSession, request: Request
) -> UserOut:
    """For a lost phone: the next login shows a new QR code. Ends the open sessions."""
    account = _other_account(session, user_id, user)
    if account.role not in _STAFF:
        raise HTTPException(status.HTTP_409_CONFLICT, "this account has no second factor")
    account.totp_enabled = False
    account.totp_secret_encrypted = None
    devices.forget(session, account.id)
    audit(session, user, "admin.totp_reset", "user", str(account.id), request)
    session.commit()
    return UserOut.model_validate(account)


@router.delete("/users/{user_id}/devices", status_code=204)
def forget_user_devices(
    user_id: uuid.UUID, user: AdminUser, session: DbSession, request: Request
) -> None:
    """For a lost computer: every browser of this person is asked for the code again."""
    if session.get(User, user_id) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "User not found")
    count = devices.forget(session, user_id)
    audit(session, user, "admin.devices_forgotten", "user", str(user_id), request, count=count)
    session.commit()


@router.get("/audit")
def list_audit(
    user: AdminUser,
    session: DbSession,
    page: Annotated[int, Query(ge=1)] = 1,
    size: Annotated[int, Query(ge=1, le=200)] = 50,
    actor_id: Annotated[uuid.UUID | None, Query(description="Who did it")] = None,
    entity_id: Annotated[uuid.UUID | None, Query(description="Whose data")] = None,
    action: Annotated[str | None, Query(max_length=60, pattern=r"^[a-z_]+\.[a-z_]+$")] = None,
    from_day: Annotated[date | None, Query(description="Day in Italy, included")] = None,
    to_day: Annotated[date | None, Query(description="Day in Italy, included")] = None,
) -> Page[AuditEntryOut]:
    # Newest first by insertion order. `at` is the transaction start: a transaction that
    # started earlier can insert later, so ordering by `at` would not follow the ids.
    day = cast(func.timezone("Europe/Rome", AuditLog.at), Date)
    wanted: list[ColumnElement[bool]] = []
    if actor_id is not None:
        wanted.append(AuditLog.actor_user_id == actor_id)
    if entity_id is not None:
        wanted.append(AuditLog.entity_id == str(entity_id))
    if action is not None:
        wanted.append(AuditLog.action == action)
    if from_day is not None:
        wanted.append(day >= from_day)
    if to_day is not None:
        wanted.append(day <= to_day)
    total = session.scalar(select(func.count()).select_from(AuditLog).where(*wanted)) or 0
    offset = (page - 1) * size
    if offset > _BIGINT_MAX:  # the database would answer 500
        return Page[AuditEntryOut](items=[], total=total)
    rows = session.execute(
        select(AuditLog, User.full_name)
        .outerjoin(User, User.id == AuditLog.actor_user_id)
        .where(*wanted)
        .order_by(AuditLog.id.desc())
        .offset(offset)
        .limit(size)
    )
    return Page[AuditEntryOut](
        items=[
            AuditEntryOut(
                id=row.id,
                at=row.at,
                actor_user_id=row.actor_user_id,
                actor_name=name,
                actor_kind=row.actor_kind,
                action=row.action,
                entity_type=row.entity_type,
                entity_id=row.entity_id,
            )
            for row, name in rows
        ],
        total=total,
    )


@router.get("/weights")
def get_weights(user: AdminUser, session: DbSession) -> WeightsOut:
    row = session.scalar(select(ScoringWeights).where(ScoringWeights.is_active))
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "no active weights")
    return WeightsOut.model_validate(row)


@router.put("/weights")
def set_weights(
    user: AdminUser,
    body: Annotated[WeightsIn, Depends(validated_weights)],
    session: DbSession,
    request: Request,
) -> WeightsOut:
    """Creates a new version; previous matches keep the version they used."""
    return publish_weights(session, body, user, request)


@router.post("/weights/preview")
def preview(
    user: AdminUser,
    body: Annotated[WeightsIn, Depends(validated_weights)],
    session: DbSession,
    request: Request,
    response: Response,
) -> WeightsPreviewOut:
    """The first three of the last searches, now and with these weights. Saves nothing. Audited."""
    response.headers["Cache-Control"] = "no-store"
    return preview_weights(session, body, user, request)


@router.get("/dashboard")
def dashboard(user: AdminUser, session: DbSession) -> DashboardOut:
    return dashboard_stats(session)


@router.get("/llm-calls")
def list_llm_calls(
    user: AdminUser,
    session: DbSession,
    page: Annotated[int, Query(ge=1)] = 1,
    size: Annotated[int, Query(ge=1, le=200)] = 50,
) -> Page[LlmCallOut]:
    total = session.scalar(select(func.count()).select_from(LlmCall)) or 0
    offset = (page - 1) * size
    if offset >= total:
        return Page[LlmCallOut](items=[], total=total)
    rows = session.scalars(
        select(LlmCall)
        .order_by(LlmCall.created_at.desc(), LlmCall.id.desc())
        .offset(offset)
        .limit(size)
    )
    return Page[LlmCallOut](items=[LlmCallOut.model_validate(row) for row in rows], total=total)


@router.get("/requests/{request_id}/personal-data")
def export_request_data(
    request_id: uuid.UUID,
    user: AdminUser,
    session: DbSession,
    request: Request,
    response: Response,
) -> PersonalDataOut:
    """A copy of all we hold on a family, for the family (arts. 15 and 20 GDPR)."""
    copy = export_request(session, request_id)
    if copy is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Request not found")
    audit(session, user, "privacy.request_exported", "care_request", str(request_id), request)
    session.commit()
    response.headers["Cache-Control"] = "no-store"
    return copy


@router.get("/caregivers/{caregiver_id}/personal-data")
def export_caregiver_data(
    caregiver_id: uuid.UUID,
    user: AdminUser,
    session: DbSession,
    request: Request,
    response: Response,
) -> PersonalDataOut:
    copy = export_caregiver(session, caregiver_id)
    if copy is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Caregiver not found")
    audit(session, user, "privacy.caregiver_exported", "caregiver", str(caregiver_id), request)
    session.commit()
    response.headers["Cache-Control"] = "no-store"
    return copy


@router.delete("/requests/{request_id}", status_code=204)
def erase_request_data(
    request_id: uuid.UUID, user: AdminUser, session: DbSession, request: Request
) -> None:
    """Erases the request, the family and the person cared for (art. 17 GDPR). No way back."""
    try:
        found = erase_request_now(session, request_id, user, request)
    except StillInUseError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from None
    if not found:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Request not found")


@router.delete("/caregivers/{caregiver_id}", status_code=204)
def erase_caregiver_data(
    caregiver_id: uuid.UUID, user: AdminUser, session: DbSession, request: Request
) -> None:
    """Erases the profile, the account and her place in past searches. No way back."""
    try:
        found = erase_caregiver_now(session, caregiver_id, user, request)
    except StillInUseError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from None
    if not found:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Caregiver not found")
