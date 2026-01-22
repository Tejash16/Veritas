"""Root and health endpoints."""

from datetime import datetime, timezone

from fastapi import APIRouter

from app.core.config import get_settings
from app.services.ai.client import ai_configured

router = APIRouter()


@router.get("/")
async def root():
    return {
        "message": "Veritas AI Auditor - Comprehensive Direct Validation Edition",
        "version": "1.0.0",
        "status": "operational",
        "ai_model": get_settings().GEMINI_MODEL,
        "features": [
            "comprehensive_gemini_pdf_extraction",
            "comprehensive_excel_extraction_no_limits",
            "direct_value_validation",
            "complete_coverage_auditing",
            "no_artificial_bottlenecks",
            "intelligent_batching",
            "large_dataset_support",
            "real_time_validation_ui"
        ],
        "improvements": {
            "excel_extraction": "Removed all artificial limits - extract ALL values",
            "pdf_extraction": "Enhanced coordinate mapping and value detection",
            "validation_ui": "Advanced filtering, pagination, and large dataset support",
            "audit_coverage": "100% comprehensive validation of all extracted values"
        }
    }


@router.get("/health")
async def health_check():
    return {
        "status": "healthy",
        "service": "veritas-comprehensive-validation",
        "ai_model": get_settings().GEMINI_MODEL,
        "ai_enabled": ai_configured(),
        "timestamp": datetime.now(timezone.utc).isoformat()
    }
