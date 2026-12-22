"""Public reference data for forms: municipalities, addresses and skills."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy.orm import Session

from app import geocoding, municipalities
from app.db import get_session
from app.families.rate_limit import SlidingWindowRateLimiter
from app.models.enums import Skill
from app.schemas.reference import (
    AddressOut,
    AddressSearchIn,
    MunicipalityOut,
    PositionIn,
    SkillOut,
)

router = APIRouter(prefix="/reference", tags=["reference"])

# Typing one address makes about ten searches.
address_limiter = SlidingWindowRateLimiter(limit=200, window_seconds=600)

SKILL_LABELS_IT: dict[Skill, str] = {
    Skill.PERSONAL_CARE: "Igiene e cura della persona",
    Skill.MOBILITY: "Mobilizzazione e trasferimenti",
    Skill.NUTRITION: "Alimentazione e preparazione dei pasti",
    Skill.HOUSEHOLD: "Cura della casa",
    Skill.SUPERVISION: "Sorveglianza, anche notturna",
    Skill.COMPANIONSHIP: "Compagnia e relazione",
    Skill.ACCOMPANIMENT: "Accompagnamento (visite, commissioni)",
    Skill.DEMENTIA: "Demenza / Alzheimer",
    Skill.PARKINSON: "Parkinson",
    Skill.BEDRIDDEN: "Persona allettata",
    Skill.POST_STROKE: "Esiti di ictus",
    Skill.DISABILITY: "Disabilità",
    Skill.END_OF_LIFE: "Fine vita",
}


@router.get("/skills")
def list_skills() -> list[SkillOut]:
    return [SkillOut(code=s, kind=s.kind, label_it=SKILL_LABELS_IT[s]) for s in Skill]


@router.get("/municipalities")
def search_municipalities(
    session: Annotated[Session, Depends(get_session)],
    q: Annotated[str, Query(min_length=2, max_length=60)],
    limit: Annotated[int, Query(ge=1, le=50)] = 10,
) -> list[MunicipalityOut]:
    found = municipalities.search_municipalities(session, q, limit)
    return [MunicipalityOut.model_validate(m) for m in found]


def rate_limit_addresses(request: Request) -> None:
    ip = request.client.host if request.client is not None else "unknown"
    if not address_limiter.allow(ip):
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            "Too many requests, please try again later",
            headers={"Retry-After": str(address_limiter.retry_after_seconds(ip))},
        )


def _unavailable() -> HTTPException:
    return HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "address search unavailable")


_ADDRESS_ERRORS: dict[int | str, dict[str, str]] = {
    503: {"description": "No map server: ask for the municipality instead"}
}


@router.post(
    "/addresses/search",
    dependencies=[Depends(rate_limit_addresses)],
    responses=_ADDRESS_ERRORS,
)
def search_addresses(body: AddressSearchIn) -> list[AddressOut]:
    """Suggestions while typing a street. Nothing is stored."""
    try:
        return geocoding.search_addresses(body.query)
    except geocoding.GeocoderUnavailableError:
        raise _unavailable() from None


@router.post(
    "/addresses/nearby",
    dependencies=[Depends(rate_limit_addresses)],
    responses=_ADDRESS_ERRORS,
)
def nearby_addresses(body: PositionIn) -> list[AddressOut]:
    """Addresses around the browser's position. The position is not stored."""
    try:
        return geocoding.nearby_addresses(body.lat, body.lon)
    except geocoding.GeocoderUnavailableError:
        raise _unavailable() from None
