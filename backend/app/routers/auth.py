"""Authentication endpoints."""

from datetime import datetime, timezone

import structlog
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials
from sqlalchemy.orm import Session

from app.core.security import create_access_token, security, verify_password, verify_token
from app.db.models import User
from app.db.session import get_db
from app.schemas.auth import LoginRequest, LoginResponse

logger = structlog.get_logger()

router = APIRouter()


@router.post("/api/auth/login", response_model=LoginResponse)
async def login(request: LoginRequest, db: Session = Depends(get_db)):
    """Enhanced authentication with detailed logging"""
    logger.debug("login_attempt", username=request.username)

    user = db.query(User).filter(User.username == request.username).first()
    if not user or not user.is_active or not verify_password(request.password, user.password_hash):
        logger.warning("login_failed", username=request.username)
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid credentials")

    user.last_login_at = datetime.now(timezone.utc)
    db.commit()

    access_token = create_access_token(
        data={"sub": user.id, "username": user.username, "role": user.role}
    )

    logger.debug("login_success", username=request.username)

    return LoginResponse(
        access_token=access_token,
        token_type="bearer",
        user={
            "user_id": user.id,
            "username": user.username,
            "email": None,  # users table has no email since Phase 2 (frontend never reads it)
            "role": user.role
        }
    )


@router.get("/api/auth/validate")
async def validate_token(credentials: HTTPAuthorizationCredentials = Depends(security), db: Session = Depends(get_db)):
    """Validate JWT token and return user info"""
    payload = verify_token(credentials)
    username = payload.get("username")

    user = db.query(User).filter(User.username == username).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    return {"username": user.username, "email": None, "role": user.role}
