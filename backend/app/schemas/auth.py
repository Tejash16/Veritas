"""Authentication request/response models."""

from pydantic import BaseModel, Field, field_validator


def check_password_bytes(value: str) -> str:
    """bcrypt truncates at 72 bytes — reject longer new passwords outright (422)."""
    if len(value.encode("utf-8")) > 72:
        raise ValueError("Password must not exceed 72 bytes")
    return value


class LoginRequest(BaseModel):
    username: str
    password: str


class LoginResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str
    must_change_password: bool
    user: dict


class RefreshRequest(BaseModel):
    refresh_token: str


class TokenPairResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str
    must_change_password: bool = False


class LogoutRequest(BaseModel):
    refresh_token: str


class ChangePasswordRequest(BaseModel):
    current_password: str
    new_password: str = Field(min_length=8)

    _check_bytes = field_validator("new_password")(check_password_bytes)
