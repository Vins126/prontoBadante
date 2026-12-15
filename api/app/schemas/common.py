from datetime import date, time
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field

LanguageCode = Annotated[str, Field(pattern=r"^[a-z]{2}$", examples=["it"])]
IstatCode = Annotated[str, Field(pattern=r"^\d{6}$", examples=["037006"])]
Weekday = Annotated[int, Field(ge=1, le=7, description="ISO weekday, 1=Monday")]


class ApiModel(BaseModel):
    model_config = ConfigDict(from_attributes=True, extra="forbid")


class Problem(ApiModel):
    """Error body (RFC 9457 style)."""

    title: str
    detail: str | None = None
    issue: str | None = Field(None, description="Spec that implements this endpoint, if pending")


class Schedule(ApiModel):
    weekdays: list[Weekday] = Field(min_length=1)
    start_time: time | None = None
    end_time: time | None = None


class Period(ApiModel):
    start: date
    end: date | None = None


class Page[T](ApiModel):
    items: list[T]
    total: int
