from __future__ import annotations

from pydantic import BaseModel, EmailStr, Field, field_validator

from app.models.enums import UserRole


class RegisterRequest(BaseModel):
    organization_name: str | None = Field(None, min_length=2, max_length=160)
    org_slug: str | None = Field(None, min_length=2, max_length=80, pattern=r"^[a-z0-9-]+$")
    email: EmailStr
    full_name: str = Field(min_length=2, max_length=160)
    password: str = Field(min_length=8, max_length=128)
    role: UserRole = UserRole.DEVELOPER
    job_title: str | None = Field(None, max_length=120)

    @field_validator("password")
    @classmethod
    def password_strength(cls, v: str) -> str:
        if not any(c.isalpha() for c in v):
            raise ValueError("Password must contain at least one letter")
        if not any(c.isdigit() for c in v):
            raise ValueError("Password must contain at least one digit")
        return v


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    #: opaque, rotated on every refresh; store it separately from the access token
    refresh_token: str | None = None
    refresh_expires_in: int | None = None


class LoginResponse(Token):
    user: "UserPublic"


class RefreshRequest(BaseModel):
    refresh_token: str = Field(min_length=16, max_length=512)


class LogoutRequest(BaseModel):
    refresh_token: str | None = Field(None, max_length=512)
    all_sessions: bool = False


class SessionInfo(BaseModel):
    id: str
    ip_address: str | None = None
    user_agent: str | None = None
    issued_at: str
    expires_at: str
    last_used_at: str | None = None
    current: bool = False


class SessionList(BaseModel):
    items: list[SessionInfo]
    total: int


class PasswordChange(BaseModel):
    current_password: str
    new_password: str = Field(min_length=8, max_length=128)

    @field_validator("new_password")
    @classmethod
    def password_strength(cls, v: str) -> str:
        if not any(c.isalpha() for c in v) or not any(c.isdigit() for c in v):
            raise ValueError("Password must contain at least one letter and one digit")
        return v


from app.schemas.user import UserPublic  # noqa: E402  (avoid circular import)

LoginResponse.model_rebuild()
