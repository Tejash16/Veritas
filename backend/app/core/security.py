"""Authentication utilities: bcrypt hashing, JWTs, refresh tokens, auth dependencies."""

import hashlib
import secrets
from datetime import datetime, timedelta, timezone

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jwt.exceptions import ExpiredSignatureError, InvalidSignatureError, PyJWTError
from passlib.context import CryptContext
from passlib.exc import UnknownHashError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.models import RefreshToken, User, uuid_or_none
from app.db.session import get_db

security = HTTPBearer()

# bcrypt is pinned to 4.0.1 — passlib 1.7.4's backend detection breaks on >= 4.1.
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

_BCRYPT_MAX_BYTES = 72


def hash_password(password: str) -> str:
    if len(password.encode("utf-8")) > _BCRYPT_MAX_BYTES:
        # Primary rejection happens in the pydantic schemas (422); this is defense in depth.
        raise ValueError("Password must not exceed 72 bytes")
    return pwd_context.hash(password)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    if len(plain_password.encode("utf-8")) > _BCRYPT_MAX_BYTES:
        return False
    try:
        return pwd_context.verify(plain_password, hashed_password)
    except (ValueError, UnknownHashError):
        # Pre-Phase-3 SHA-256 hashes are not bcrypt-parseable; such logins fail
        # cleanly and admin password reset is the recovery path.
        return False


def create_access_token(data: dict, expires_delta: timedelta | None = None) -> str:
    settings = get_settings()
    to_encode = data.copy()

    now = datetime.now(timezone.utc)  # aware UTC
    expire = now + (expires_delta or timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES))

    to_encode.update({
        "exp": expire,  # PyJWT accepts aware datetimes and converts to timestamp
        "iat": now,
        "nbf": now,
    })

    return jwt.encode(to_encode, settings.SECRET_KEY, algorithm=settings.ALGORITHM)


def _hash_refresh_token(raw_token: str) -> str:
    # sha256, not bcrypt: the token carries ~256 bits of entropy, so a slow hash
    # buys nothing, while a deterministic digest allows an indexed unique lookup.
    return hashlib.sha256(raw_token.encode()).hexdigest()


def issue_refresh_token(db: Session, user_id: str) -> str:
    """Create a refresh-token row and return the raw token. Caller commits."""
    settings = get_settings()
    raw_token = secrets.token_urlsafe(43)
    db.add(RefreshToken(
        user_id=user_id,
        token_hash=_hash_refresh_token(raw_token),
        expires_at=datetime.now(timezone.utc) + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS),
    ))
    return raw_token


def consume_refresh_token(db: Session, raw_token: str) -> RefreshToken:
    """Validate and revoke (rotate) a refresh token; 401 on any failure. Caller commits."""
    token = (
        db.query(RefreshToken)
        .filter(RefreshToken.token_hash == _hash_refresh_token(raw_token))
        .first()
    )
    now = datetime.now(timezone.utc)
    if token is None or token.revoked_at is not None or token.expires_at <= now:
        # A replayed (already-revoked) token is rejected exactly like an unknown one.
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid refresh token")
    token.revoked_at = now
    return token


def revoke_all_refresh_tokens(db: Session, user_id: str) -> None:
    """Revoke every outstanding refresh token for a user. Caller commits."""
    db.query(RefreshToken).filter(
        RefreshToken.user_id == user_id,
        RefreshToken.revoked_at.is_(None),
    ).update({"revoked_at": datetime.now(timezone.utc)}, synchronize_session=False)


def verify_token(credentials: HTTPAuthorizationCredentials) -> dict:
    settings = get_settings()
    try:
        payload = jwt.decode(credentials.credentials, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
        user_id: str = payload.get("sub")
        if user_id is None:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid credentials")
        return payload
    except ExpiredSignatureError:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Token expired")
    except (PyJWTError, InvalidSignatureError):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid credentials")


def get_current_active_user(
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db),
) -> User:
    payload = verify_token(credentials)
    user_id = uuid_or_none(payload.get("sub"))
    if user_id is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid credentials")

    user = db.query(User).filter(User.id == user_id).first()
    if user is None or not user.is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found")
    return user


def require_admin(user: User = Depends(get_current_active_user)) -> User:
    if user.role != "admin":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Admin privileges required")
    return user
