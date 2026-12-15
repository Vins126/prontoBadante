"""Public reference data for forms: municipalities and skills."""

from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_session
from app.models import Municipality
from app.models.enums import Skill
from app.schemas.reference import MunicipalityOut, SkillOut

router = APIRouter(prefix="/reference", tags=["reference"])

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
    stmt = (
        select(Municipality)
        .where(Municipality.name.ilike(f"{q}%"))
        .order_by(Municipality.name)
        .limit(limit)
    )
    return [MunicipalityOut.model_validate(m) for m in session.scalars(stmt)]
