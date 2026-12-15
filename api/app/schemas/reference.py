from app.models.enums import Skill, SkillKind
from app.schemas.common import ApiModel, IstatCode


class MunicipalityOut(ApiModel):
    istat_code: IstatCode
    name: str
    province: str
    cap: str


class SkillOut(ApiModel):
    code: Skill
    kind: SkillKind
    label_it: str
