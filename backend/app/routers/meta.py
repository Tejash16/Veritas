"""Root and health endpoints."""

from datetime import datetime, timezone

from fastapi import APIRouter

from app.core.config import APP_NAME, APP_VERSION, get_settings
from app.services.ai.client import ai_configured

router = APIRouter()


@router.get("/")
async def root():
    return {
        "name": APP_NAME,
        "version": APP_VERSION,
        "status": "operational",
    }


@router.get("/health")
async def health_check():
    return {
        "status": "healthy",
        "service": "veritas-backend",
        "ai_model": get_settings().GEMINI_MODEL,
        "ai_enabled": ai_configured(),
        "timestamp": datetime.now(timezone.utc).isoformat()
    }
