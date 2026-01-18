"""Admin-only user management endpoints."""

import secrets

import structlog
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.security import hash_password, require_admin, revoke_all_refresh_tokens
from app.db.models import User, uuid_or_none
from app.db.session import get_db
from app.schemas.admin import AdminCreateUser, AdminUpdateUser, ResetPasswordResponse, UserOut

logger = structlog.get_logger()

router = APIRouter(prefix="/api/admin", tags=["admin"])


def _user_out(user: User) -> UserOut:
    return UserOut(
        user_id=user.id,
        username=user.username,
        role=user.role,
        is_active=user.is_active,
        must_change_password=user.must_change_password,
        created_at=user.created_at,
        last_login_at=user.last_login_at,
    )


def _get_user_or_404(db: Session, user_id: str) -> User:
    normalized = uuid_or_none(user_id)
    user = db.query(User).filter(User.id == normalized).first() if normalized else None
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    return user


@router.get("/users", response_model=list[UserOut])
async def list_users(
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    users = db.query(User).order_by(User.created_at).all()
    return [_user_out(u) for u in users]


@router.post("/users", response_model=UserOut, status_code=status.HTTP_201_CREATED)
async def create_user(
    request: AdminCreateUser,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    existing = db.query(User).filter(User.username == request.username).first()
    if existing is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Username already exists")

    # The admin chose this password, so the same forced-change rule as
    # reset-password applies on the user's first login.
    user = User(
        username=request.username,
        password_hash=hash_password(request.password),
        role=request.role,
        must_change_password=True,
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    logger.info("user_created", user_id=user.id, role=user.role, created_by=admin.id)
    return _user_out(user)


@router.patch("/users/{user_id}", response_model=UserOut)
async def update_user(
    user_id: str,
    request: AdminUpdateUser,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    user = _get_user_or_404(db, user_id)

    # Lockout prevention: an admin cannot deactivate or demote themselves.
    if user.id == admin.id:
        if request.is_active is False or (request.role is not None and request.role != "admin"):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="You cannot deactivate or demote your own account",
            )

    if request.role is not None:
        user.role = request.role
    if request.is_active is not None:
        user.is_active = request.is_active
        if request.is_active is False:
            # Access tokens die via the per-request is_active check; this kills refresh.
            revoke_all_refresh_tokens(db, user.id)

    db.commit()
    db.refresh(user)

    logger.info("user_updated", user_id=user.id, updated_by=admin.id)
    return _user_out(user)


@router.post("/users/{user_id}/reset-password", response_model=ResetPasswordResponse)
async def reset_password(
    user_id: str,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    user = _get_user_or_404(db, user_id)

    temp_password = secrets.token_urlsafe(9)  # ~12 chars, shown once to the admin
    user.password_hash = hash_password(temp_password)
    user.must_change_password = True
    revoke_all_refresh_tokens(db, user.id)
    db.commit()

    logger.info("password_reset", user_id=user.id, reset_by=admin.id)
    return ResetPasswordResponse(temp_password=temp_password)
