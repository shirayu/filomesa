"""Authentication response schemas."""

from datetime import datetime

from pydantic import BaseModel

from filomesa.domain.auth.models import UserInfo
from filomesa.domain.value_objects.identifiers import AuthSessionId


class LoginResponse(BaseModel):
    """Login response schema with API-specific fields."""

    user: UserInfo
    session_expires_at: datetime


class CsrfCookieResponse(BaseModel):
    """Name the browser stores the freshly issued CSRF cookie under."""

    cookie_name: str


class LogoutResponse(BaseModel):
    """Logout response schema."""

    message: str
    remaining_active_session_count: int


class AuthSessionResponse(BaseModel):
    """Safe browser auth session metadata for the owning user."""

    auth_session_id: AuthSessionId
    created_at: datetime | None
    last_seen_at: datetime | None
    expires_at: datetime
    is_current: bool
    device_label: str | None


class AuthSessionsResponse(BaseModel):
    """Active browser auth sessions for the authenticated user."""

    sessions: list[AuthSessionResponse]


class UserResponse(UserInfo):
    """User response schema for /me endpoint."""

    session_expires_at: datetime | None = None


class RefreshTokenResponse(BaseModel):
    """Refresh token response schema."""

    session_expires_at: datetime
