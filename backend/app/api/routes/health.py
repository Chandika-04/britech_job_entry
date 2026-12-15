from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database.session import get_db
from app.workers.extraction_worker import worker_alive

router = APIRouter(tags=["health"])


@router.get("/health")
def health(db: Session = Depends(get_db)) -> dict:
    db.execute(text("SELECT 1"))
    settings = get_settings()
    return {
        "status": "ok",
        "extraction_provider": settings.extraction_provider,
        "shopkeeper_provider": settings.shopkeeper_provider,
        "shopkeeper_expected_database": settings.shopkeeper_expected_database,
        "anthropic_configured": bool(settings.anthropic_api_key),
        "anthropic_model": settings.anthropic_model,
        # False means uploaded POs will not be extracted until the app restarts.
        "worker_enabled": settings.worker_enabled,
        "worker_alive": worker_alive(),
    }
