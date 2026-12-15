from fastapi import APIRouter
from pydantic import BaseModel
from sqlalchemy import text

from app.db import get_engine

router = APIRouter(tags=["health"])


class HealthOut(BaseModel):
    status: str
    database: str


@router.get("/health")
def health() -> HealthOut:
    try:
        with get_engine().connect() as conn:
            conn.execute(text("SELECT 1"))
        db = "ok"
    except Exception:  # pragma: no cover - depends on infra
        db = "unavailable"
    return HealthOut(status="ok", database=db)
