"""User-related SQLModel database models."""

import uuid
from datetime import UTC, datetime
from typing import ClassVar

from sqlalchemy import Column, ForeignKey, Index, event
from sqlmodel import Field, SQLModel

from filomesa.domain.constants import DatabaseSettings
from filomesa.domain.value_objects.identifiers import UserId, WorkflowId
from filomesa.domain.value_objects.user_role import UserRole
from filomesa.infrastructure.database.model_utils import (
    ensure_utc_timezone as _ensure_utc_timezone,
)
from filomesa.infrastructure.database.model_utils import (
    utc_datetime_column as _utc_datetime_column,
)


class User(SQLModel, table=True):
    """User model for authentication and authorization."""

    __tablename__: ClassVar[str] = "users"  # pyright: ignore[reportIncompatibleVariableOverride]  # SQLModel requires explicit table name overrides
    __table_args__ = (Index("idx_users_expires_at", "expires_at"),)

    id: UserId | None = Field(default_factory=uuid.uuid4, primary_key=True)
    username: str = Field(unique=True, index=True, max_length=DatabaseSettings.USERNAME_LENGTH)
    email: str | None = Field(default=None, max_length=DatabaseSettings.EMAIL_LENGTH)
    role: UserRole = Field(default=UserRole.USER)
    is_active: bool = Field(default=True)
    token_version: int = Field(default=0)
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC), sa_column=_utc_datetime_column())
    expires_at: datetime | None = Field(default=None, sa_column=_utc_datetime_column(nullable=True))


event.listen(User, "load", _ensure_utc_timezone)


class LocalCredential(SQLModel, table=True):
    """Local password credential owned independently from the user profile."""

    __tablename__: ClassVar[str] = "local_credentials"  # pyright: ignore[reportIncompatibleVariableOverride]  # SQLModel requires explicit table name overrides

    user_id: UserId = Field(
        sa_column=Column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, primary_key=True),
    )
    password_hash: str = Field(max_length=DatabaseSettings.HASHED_PASSWORD_LENGTH)
    password_changed_at: datetime | None = Field(default=None, sa_column=_utc_datetime_column(nullable=True))


event.listen(LocalCredential, "load", _ensure_utc_timezone)


class FederatedIdentity(SQLModel, table=True):
    """External identity key reserved for future federation providers."""

    __tablename__: ClassVar[str] = "federated_identities"  # pyright: ignore[reportIncompatibleVariableOverride]  # SQLModel requires explicit table name overrides
    __table_args__ = (
        Index("uq_federated_identities_issuer_subject", "issuer", "subject", unique=True),
        Index("ix_federated_identities_user_id", "user_id"),
    )

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    user_id: UserId = Field(
        sa_column=Column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
    )
    issuer: str = Field(max_length=2048)
    subject: str = Field(max_length=2048)
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC), sa_column=_utc_datetime_column())
    last_authenticated_at: datetime | None = Field(default=None, sa_column=_utc_datetime_column(nullable=True))


event.listen(FederatedIdentity, "load", _ensure_utc_timezone)


class UserSetting(SQLModel, table=True):
    """User setting model."""

    __tablename__: ClassVar[str] = "user_settings"  # pyright: ignore[reportIncompatibleVariableOverride]  # SQLModel requires explicit table name overrides

    # lint: primitive-type-exempt - database persistence representation
    user_id: uuid.UUID = Field(
        sa_column=Column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, primary_key=True),
    )
    settings_json: str = Field(default="{}")


class UserWorkflow(SQLModel, table=True):
    """Per-user workflow definition storage."""

    __tablename__: ClassVar[str] = "user_workflows"  # pyright: ignore[reportIncompatibleVariableOverride]  # SQLModel requires explicit table name overrides
    __table_args__ = (
        Index("uq_user_workflows_user_id_id", "user_id", "id", unique=True),
        Index("idx_user_workflows_user_id", "user_id"),
        Index("idx_user_workflows_user_id_enabled", "user_id", "enabled"),
        Index("idx_user_workflows_user_id_updated_at", "user_id", "updated_at"),
    )

    id: WorkflowId = Field(primary_key=True)
    user_id: UserId = Field(
        sa_column=Column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
    )
    workflow_json: str = Field(default="{}")
    enabled: bool = Field(default=True)
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC), sa_column=_utc_datetime_column())
    updated_at: datetime = Field(default_factory=lambda: datetime.now(UTC), sa_column=_utc_datetime_column())


event.listen(UserWorkflow, "load", _ensure_utc_timezone)


class ApiKey(SQLModel, table=True):
    """API key model for programmatic access."""

    __tablename__: ClassVar[str] = "api_keys"  # pyright: ignore[reportIncompatibleVariableOverride]  # SQLModel requires explicit table name overrides

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    created_by: UserId = Field(
        sa_column=Column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True),
    )
    name: str = Field(max_length=DatabaseSettings.API_KEY_NAME_LENGTH)
    key_hash: str = Field(unique=True, index=True, max_length=DatabaseSettings.HASHED_PASSWORD_LENGTH)
    scope: UserRole = Field(default=UserRole.USER)
    is_active: bool = Field(default=True)
    last_used_at: datetime | None = Field(default=None, sa_column=_utc_datetime_column(nullable=True))
    expires_at: datetime | None = Field(default=None, sa_column=_utc_datetime_column(nullable=True))
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC), sa_column=_utc_datetime_column())


event.listen(ApiKey, "load", _ensure_utc_timezone)
