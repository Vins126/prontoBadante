"""FastAPI application entry point."""

from fastapi import FastAPI

from app.routers import admin, auth, caregivers, family, health, matches, reference, requests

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

for module in (health, reference, auth, caregivers, family, requests, matches, admin):
    app.include_router(module.router)
