"""Health check endpoints."""

from datetime import datetime, timezone

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_db
from app.schemas import HealthResponse

router = APIRouter(tags=["health"])
settings = get_settings()

APP_VERSION = "2.0.0-p4.2"


@router.get("/health", response_model=HealthResponse, summary="健康检查")
def health(db: Session = Depends(get_db)) -> HealthResponse:
    db_status = "up"
    db_name: str | None = None
    cluster: str | None = None
    try:
        db_name, cluster = db.execute(text("SELECT current_database(), current_setting('cluster_name')")).one()
    except Exception:  # noqa: BLE001 - health must never raise
        db_status = "down"
    return HealthResponse(
        status="ok" if db_status == "up" else "degraded",
        database=db_status,
        database_name=db_name,
        database_cluster=cluster,
        app=settings.app_name,
        version=APP_VERSION,
        time=datetime.now(timezone.utc),
    )
