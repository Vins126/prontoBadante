from datetime import date

from pydantic import Field

from app.schemas.common import ApiModel


class CostLineOut(ApiModel):
    """A month, in euro."""

    label_it: str
    pay: float = Field(description="Gross minimum pay")
    thirteenth: float = Field(description="Share of the thirteenth month")
    severance: float = Field(description="Share of the severance pay (TFR)")
    contributions: float = Field(description="What the employer adds, INPS and care fund")
    total: float


class CostEstimateOut(ApiModel):
    """Indicative cost for the family, with the official minimum pay. Never used in the matching."""

    low: int
    high: int
    weekly_hours: float | None = Field(description="Only when paid by the hour")
    too_much_for_one: bool = Field(
        description="More hours or days than one person can do: it will cost more"
    )
    lines: list[CostLineOut]
    leaves_out_it: list[str]
    valid_from: date
    valid_to: date
    expired: bool = Field(description="On the first day of work these figures are no longer valid")
    source: str
    source_it: str
