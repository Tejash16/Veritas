"""Admin user-management request/response models."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from app.schemas.auth import check_password_bytes


class UserOut(BaseModel):
    user_id: str
    username: str
    role: str
    is_active: bool
    must_change_password: bool
    created_at: datetime
    last_login_at: datetime | None


class AdminCreateUser(BaseModel):
    username: str = Field(min_length=3, max_length=64)
    password: str = Field(min_length=8)
    role: Literal["admin", "auditor"]

    _check_bytes = field_validator("password")(check_password_bytes)


class AdminUpdateUser(BaseModel):
    is_active: bool | None = None
    role: Literal["admin", "auditor"] | None = None


class ResetPasswordResponse(BaseModel):
    temp_password: str
