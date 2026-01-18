"""Authentication endpoints: login (rate-limited), refresh, logout, change-password, validate."""

import random
from datetime import datetime, timedelta, timezone

import structlog
from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.core.security import (
    _hash_refresh_token,
    consume_refresh_token,
    create_access_token,
    get_current_active_user,
    hash_password,
    issue_refresh_token,
    pwd_context,
    revoke_all_refresh_tokens,
    verify_password,
)
from app.db.models import LoginAttempt, RefreshToken, User
from app.db.session import get_db
from app.schemas.auth import (
    ChangePasswordRequest,
    LoginRequest,
    LoginResponse,
    LogoutRequest,
    RefreshRequest,
    TokenPairResponse,
)

logger = structlog.get_logger()

router = APIRouter()

# Verified when the username does not exist, so response timing does not
# reveal whether a username is registered.
_DUMMY_HASH = pwd_context.hash("veritas-dummy-password")

_LOCKOUT_WINDOW = timedelta(minutes=15)
_MAX_FAILURES_PER_USERNAME = 10
_MAX_FAILURES_PER_IP = 30


def _client_ip(request: Request) -> str:
    # X-Forwarded-For is trustworthy only because nginx fronts the backend on the
    # compose network; the backend port is bound to localhost. Under TestClient
    # there is no header and client.host is "testclient".
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def _issue_pair(db: Session, user: User) -> tuple[str, str]:
    access_token = create_access_token(data={"sub": user.id, "role": user.role})
    refresh_token = issue_refresh_token(db, user.id)
    return access_token, refresh_token


def _prune_old_rows(db: Session) -> None:
    """Opportunistic cleanup (~1-in-50 logins): stale attempts and dead refresh tokens."""
    now = datetime.now(timezone.utc)
    db.query(LoginAttempt).filter(LoginAttempt.created_at < now - timedelta(hours=24)).delete(
        synchronize_session=False
    )
    week_ago = now - timedelta(days=7)
    db.query(RefreshToken).filter(
        (RefreshToken.expires_at < week_ago) | (RefreshToken.revoked_at < week_ago)
    ).delete(synchronize_session=False)
    db.commit()


@router.post("/api/auth/login", response_model=LoginResponse)
async def login(request: LoginRequest, http_request: Request, db: Session = Depends(get_db)):
    """Rate-limited login returning an access/refresh token pair."""
    ip = _client_ip(http_request)
    cutoff = datetime.now(timezone.utc) - _LOCKOUT_WINDOW

    # Lockout check happens before any password work, and a 429 records no
    # attempt row — being locked out must not extend the lockout.
    username_failures = (
        db.query(LoginAttempt)
        .filter(
            LoginAttempt.username == request.username,
            LoginAttempt.success.is_(False),
            LoginAttempt.created_at >= cutoff,
        )
        .count()
    )
    if username_failures >= _MAX_FAILURES_PER_USERNAME:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many failed login attempts. Try again in a few minutes.",
        )
    ip_failures = (
        db.query(LoginAttempt)
        .filter(
            LoginAttempt.ip == ip,
            LoginAttempt.success.is_(False),
            LoginAttempt.created_at >= cutoff,
        )
        .count()
    )
    if ip_failures >= _MAX_FAILURES_PER_IP:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many failed login attempts. Try again in a few minutes.",
        )

    user = db.query(User).filter(User.username == request.username).first()
    if user is None:
        verify_password(request.password, _DUMMY_HASH)
        ok = False
    else:
        ok = user.is_active and verify_password(request.password, user.password_hash)

    db.add(LoginAttempt(username=request.username[:64], ip=ip, success=ok))

    if not ok:
        db.commit()
        logger.debug("login_failed", username=request.username)
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid credentials")

    user.last_login_at = datetime.now(timezone.utc)
    access_token, refresh_token = _issue_pair(db, user)
    db.commit()

    if random.random() < 0.02:
        _prune_old_rows(db)

    logger.debug("login_success", username=user.username)

    return LoginResponse(
        access_token=access_token,
        refresh_token=refresh_token,
        token_type="bearer",
        must_change_password=user.must_change_password,
        user={"user_id": user.id, "username": user.username, "role": user.role},
    )


@router.post("/api/auth/refresh", response_model=TokenPairResponse)
async def refresh(request: RefreshRequest, db: Session = Depends(get_db)):
    """Rotate a refresh token: revoke the presented one, return a fresh pair."""
    token = consume_refresh_token(db, request.refresh_token)

    user = db.query(User).filter(User.id == token.user_id).first()
    if user is None or not user.is_active:
        db.commit()  # keep the replayed-token revocation even when the user is gone/disabled
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid refresh token")

    access_token, refresh_token = _issue_pair(db, user)
    db.commit()

    return TokenPairResponse(
        access_token=access_token,
        refresh_token=refresh_token,
        token_type="bearer",
        must_change_password=user.must_change_password,
    )


@router.post("/api/auth/logout")
async def logout(request: LogoutRequest, db: Session = Depends(get_db)):
    """Revoke the presented refresh token. Idempotent — always 200, no existence oracle."""
    token = (
        db.query(RefreshToken)
        .filter(RefreshToken.token_hash == _hash_refresh_token(request.refresh_token))
        .first()
    )
    if token is not None and token.revoked_at is None:
        token.revoked_at = datetime.now(timezone.utc)
        db.commit()
    return {"detail": "Logged out"}


@router.post("/api/auth/change-password", response_model=TokenPairResponse)
async def change_password(
    request: ChangePasswordRequest,
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
):
    """Change the caller's password; revokes all refresh tokens and returns a fresh pair."""
    if not verify_password(request.current_password, current_user.password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Current password is incorrect")

    current_user.password_hash = hash_password(request.new_password)
    current_user.must_change_password = False
    revoke_all_refresh_tokens(db, current_user.id)
    access_token, refresh_token = _issue_pair(db, current_user)
    db.commit()

    logger.info("password_changed", user_id=current_user.id)

    return TokenPairResponse(
        access_token=access_token,
        refresh_token=refresh_token,
        token_type="bearer",
        must_change_password=False,
    )


@router.get("/api/auth/validate")
async def validate_token(current_user: User = Depends(get_current_active_user)):
    """Validate the access token and return the current user."""
    return {
        "user_id": current_user.id,
        "username": current_user.username,
        "role": current_user.role,
        "must_change_password": current_user.must_change_password,
    }
