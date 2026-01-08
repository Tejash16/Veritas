"""FastAPI application factory for Veritas AI Auditor."""

import os
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import get_settings
from app.core.logging import configure_logging
from app.core.security import hash_password
from app.db.init_db import create_default_users, initialize_database, migrate_database
from app.routers import audit, auth, excel, files, meta, processing, uploads, validation


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    configure_logging(settings.DEBUG)
    os.makedirs(settings.UPLOAD_DIR, exist_ok=True)
    initialize_database()
    migrate_database()
    create_default_users(hash_password)
    yield


def create_app() -> FastAPI:
    settings = get_settings()

    app = FastAPI(
        title="Veritas AI Auditor - Comprehensive Direct Validation Edition",
        description="Advanced enterprise presentation validation with comprehensive extraction and 100% coverage",
        version="13.0.0",  # Updated version for comprehensive features
        lifespan=lifespan,
    )

    # CORS middleware — only when origins are configured (empty in same-origin deployments)
    if settings.CORS_ORIGINS:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=settings.CORS_ORIGINS,
            allow_credentials=True,
            allow_methods=["*"],
            allow_headers=["*"],
        )

    app.include_router(meta.router)
    app.include_router(excel.router, prefix="/api/excel", tags=["excel"])
    app.include_router(auth.router, tags=["auth"])
    app.include_router(uploads.router, tags=["uploads"])
    app.include_router(processing.router, tags=["processing"])
    app.include_router(validation.router, tags=["validation"])
    app.include_router(audit.router, tags=["audit"])
    app.include_router(files.router, tags=["files"])

    return app


app = create_app()

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=8008, reload=True)
