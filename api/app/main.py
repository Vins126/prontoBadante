"""FastAPI application entry point."""

from fastapi import FastAPI, Request, status
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.config import get_settings
from app.routers import (
    admin,
    auth,
    callbacks,
    caregivers,
    family,
    health,
    matches,
    phone_drafts,
    proposals,
    reference,
    requests,
    todo,
)

app = FastAPI(
    title="prontoBadante API",
    version="0.1.0",
    summary="Matches certified caregivers with elderly people who need care.",
    description=(
        "The AI proposes, the code decides, the operator confirms. "
        "Endpoints answering 501 are contracts not implemented yet: see docs/specs/."
    ),
    license_info={"name": "Apache-2.0", "identifier": "Apache-2.0"},
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=get_settings().cors_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
    allow_headers=["Content-Type"],
)


@app.exception_handler(RequestValidationError)
async def validation_error_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
    # A missing field's input can be the entire form. Exclude it before encoding.
    errors = jsonable_encoder(exc.errors(), include={"type", "loc", "msg", "ctx"})

    # Pydantic puts rejected mapping keys in both key and value error locations.
    invalid_keys = {
        tuple(error["loc"][:-1])
        for error in errors
        if error["type"] != "extra_forbidden" and error["loc"][-1:] == ["[key]"]
    }
    for error in errors:
        loc = error["loc"]
        if error["type"] == "extra_forbidden" or tuple(loc) in invalid_keys:
            loc[-1] = "field"
        elif loc[-1:] == ["[key]"]:
            loc[-2] = "field"

        # Email and UUID parsers can quote rejected text in both msg and ctx.
        ctx = error.get("ctx", {})
        if loc[-1:] == ["email"] and "reason" in ctx:
            error["msg"] = ctx["reason"] = "invalid email address"
        elif error["type"] == "uuid_parsing" and "error" in ctx:
            error["msg"] = ctx["error"] = "invalid UUID"

    return JSONResponse({"detail": errors}, status_code=status.HTTP_422_UNPROCESSABLE_CONTENT)


for module in (
    health,
    reference,
    auth,
    caregivers,
    family,
    callbacks,
    phone_drafts,
    todo,
    requests,
    matches,
    proposals,
    admin,
):
    app.include_router(module.router)
