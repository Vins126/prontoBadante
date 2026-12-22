from pydantic import Field

from app.models.enums import Skill, SkillKind
from app.schemas.common import ApiModel, IstatCode


class MunicipalityOut(ApiModel):
    istat_code: IstatCode
    name: str
    province: str
    cap: str


class AddressSearchIn(ApiModel):
    """In the body, not in the URL: addresses must not end up in access logs."""

    query: str = Field(min_length=3, max_length=200)


class PositionIn(ApiModel):
    lat: float = Field(ge=-90, le=90)
    lon: float = Field(ge=-180, le=180)


class AddressOut(ApiModel):
    street: str
    house_number: str | None
    postal_code: str | None
    municipality: MunicipalityOut
    lat: float
    lon: float


class SkillOut(ApiModel):
    code: Skill
    kind: SkillKind
    label_it: str
