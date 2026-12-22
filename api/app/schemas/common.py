from datetime import date, time
from typing import Annotated, Self

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    ModelWrapValidatorHandler,
    ValidationError,
    field_validator,
    model_validator,
)
from pydantic_core import ErrorDetails, InitErrorDetails, PydanticCustomError

MAX_PASSWORD_LENGTH = 128
PersonName = Annotated[str, Field(min_length=1, max_length=80, pattern=r"\S")]

LanguageCode = Annotated[str, Field(pattern=r"^[a-z]{2}$", examples=["it"])]
IstatCode = Annotated[str, Field(pattern=r"^\d{6}$", examples=["037006"])]
Weekday = Annotated[int, Field(ge=1, le=7, description="ISO weekday, 1=Monday")]


class ApiModel(BaseModel):
    model_config = ConfigDict(from_attributes=True, extra="forbid")

    @field_validator("*", mode="before")
    @classmethod
    def _no_nul_characters(cls, value: object) -> object:
        """PostgreSQL text cannot hold NUL: answer 422 here instead of a 500 on insert."""
        items = value if isinstance(value, list) else [value]
        if any(isinstance(item, str) and "\x00" in item for item in items):
            raise ValueError("must not contain NUL characters")
        return value


def _form_error(error: ErrorDetails) -> InitErrorDetails:
    kind = error["type"]
    context = error.get("ctx") or {}
    if kind == "string_too_long":
        message = f"at most {context['max_length']} characters"
    elif kind == "string_too_short":
        message = f"at least {context['min_length']} characters"
    elif kind in {"duplicate_weekday", "invalid_expiry"}:
        message = error["msg"]
    elif kind == "missing":
        message = "field required"
    else:
        message = "invalid value"
    # Keep only numeric limits from ctx: text there (an email reason, a pattern) can quote input.
    return {
        "loc": error["loc"],
        "type": PydanticCustomError(
            kind, message, {k: v for k, v in context.items() if isinstance(v, int | float)}
        ),
        "input": None,
    }


class FormInput(ApiModel):
    @model_validator(mode="wrap")
    @classmethod
    def _protect_form_data(cls, data: object, handler: ModelWrapValidatorHandler[Self]) -> Self:
        # FastAPI echoes validation inputs, including the whole form for a missing field.
        try:
            return handler(data)
        except ValidationError as exc:
            errors = [_form_error(e) for e in exc.errors(include_input=False)]
            raise ValidationError.from_exception_data(cls.__name__, errors) from None


class Problem(ApiModel):
    """Error body (RFC 9457 style)."""

    title: str
    detail: str | None = None
    issue: str | None = Field(None, description="Spec that implements this endpoint, if pending")


class Schedule(ApiModel):
    weekdays: list[Weekday] = Field(min_length=1, json_schema_extra={"uniqueItems": True})
    start_time: time | None = None
    end_time: time | None = None

    @field_validator("weekdays")
    @classmethod
    def _unique_weekdays(cls, days: list[int]) -> list[int]:
        if len(set(days)) != len(days):
            raise PydanticCustomError("duplicate_weekday", "weekdays must not repeat")
        return days


class Period(ApiModel):
    start: date
    end: date | None = None


class AddressIn(ApiModel):
    """A street chosen in the form, with the point the map gives for it (ADR 0007)."""

    street: str = Field(min_length=1, max_length=200, pattern=r"\S")
    house_number: str | None = Field(None, max_length=20)
    postal_code: str | None = Field(None, pattern=r"^\d{5}$")
    lat: float = Field(ge=35, le=47.5, description="Italy only")
    lon: float = Field(ge=6, le=19, description="Italy only")


class Page[T](ApiModel):
    items: list[T]
    total: int
