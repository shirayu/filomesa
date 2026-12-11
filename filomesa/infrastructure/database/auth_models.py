"""Authentication-related SQLModel database models."""

import uuid
from datetime import UTC, datetime
from typing import Any, ClassVar

from sqlalchemy import Column, DateTime, ForeignKey, Index, event, inspect
from sqlmodel import Field, SQLModel

from filomesa.domain.value_objects.identifiers import AuthSessionId, RefreshSessionId, RefreshTokenFamilyId, UserId


def _ensure_utc_timezone(target: Any, _context: Any) -> None:
    """Convert naive datetime fields to UTC-aware datetime after loading from database."""
    mapper = inspect(target.__class__)
    for column in mapper.columns:
        if isinstance(column.type, DateTime):
            field_value = getattr(target, column.key, None)
            if isinstance(field_value, datetime) and field_value.tzinfo is None:
                setattr(target, column.key, field_value.replace(tzinfo=UTC))


def _utc_datetime_column(nullable: bool = False) -> Column[datetime]:
    """Return a timezone-aware datetime column."""
    return Column(DateTime(timezone=True), nullable=nullable)


class RefreshSession(SQLModel, table=True):
    """Refresh token session model."""

    __tablename__: ClassVar[str] = "refresh_sessions"  # pyright: ignore[reportIncompatibleVariableOverride]  # SQLModel requires explicit table name overrides
    __table_args__ = (
        Index("idx_refresh_sessions_token_family_id", "token_family_id"),
        Index("idx_refresh_sessions_user_id_revoked_at", "user_id", "revoked_at"),
        Index("idx_refresh_sessions_family_revoked_at", "token_family_id", "revoked_at"),
    )

    id: RefreshSessionId | None = Field(default_factory=uuid.uuid4, primary_key=True)
    user_id: UserId = Field(
        sa_column=Column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True),
    )
    token_hash: str = Field(unique=True, index=True, max_length=64)
    token_family_id: RefreshTokenFamilyId
    expires_at: datetime = Field(sa_column=_utc_datetime_column())
    revoked_at: datetime | None = Field(default=None, sa_column=_utc_datetime_column(nullable=True))
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC), sa_column=_utc_datetime_column())
    rotated_from_id: RefreshSessionId | None = Field(
        default=None,
        sa_column=Column(ForeignKey("refresh_sessions.id", ondelete="SET NULL"), nullable=True, index=True),
    )


event.listen(RefreshSession, "load", _ensure_utc_timezone)


class AuthSession(SQLModel, table=True):
    """Browser access session model."""

    __tablename__: ClassVar[str] = "auth_sessions"  # pyright: ignore[reportIncompatibleVariableOverride]  # SQLModel requires explicit table name overrides
    __table_args__ = (
        Index("idx_auth_sessions_user_id_revoked_at", "user_id", "revoked_at"),
        Index("idx_auth_sessions_family_revoked_at", "token_family_id", "revoked_at"),
        Index("idx_auth_sessions_expires_at", "expires_at"),
    )

    id: AuthSessionId | None = Field(default_factory=uuid.uuid4, primary_key=True)
    user_id: UserId = Field(
        sa_column=Column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True),
    )
    token_hash: str = Field(unique=True, index=True, max_length=64)
    expires_at: datetime = Field(sa_column=_utc_datetime_column())
    revoked_at: datetime | None = Field(default=None, sa_column=_utc_datetime_column(nullable=True))
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC), sa_column=_utc_datetime_column())
    last_seen_at: datetime | None = Field(default=None, sa_column=_utc_datetime_column(nullable=True))
    refresh_session_id: RefreshSessionId | None = Field(
        default=None,
        sa_column=Column(ForeignKey("refresh_sessions.id", ondelete="SET NULL"), nullable=True, index=True),
    )
    token_family_id: RefreshTokenFamilyId | None = Field(default=None, index=True)


event.listen(AuthSession, "load", _ensure_utc_timezone)


class AuthSessionDeviceInfo(SQLModel, table=True):
    """Device label captured once for a refresh token family."""

    __tablename__: ClassVar[str] = "auth_session_device_info"  # pyright: ignore[reportIncompatibleVariableOverride]  # SQLModel requires explicit table name overrides

    token_family_id: RefreshTokenFamilyId = Field(primary_key=True)
    device_label: str | None = Field(default=None, max_length=255)
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC), sa_column=_utc_datetime_column())


event.listen(AuthSessionDeviceInfo, "load", _ensure_utc_timezone)
