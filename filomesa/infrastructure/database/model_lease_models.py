"""Database tables for backend model leases."""

from datetime import datetime
from typing import ClassVar

from sqlalchemy import Column, ForeignKey, Index, String, UniqueConstraint, event
from sqlmodel import Field, SQLModel  # pyright: ignore[reportUnknownVariableType]

from filomesa.domain.value_objects.identifiers import UserId, WireModelId
from filomesa.domain.value_objects.model_lease import (
    ModelLeaseCommandId,
    ModelLeaseControlRevision,
    ModelLeaseId,
    ModelLeaseOwnerId,
    ModelLeaseProviderFailureState,
    generate_model_lease_id,
)
from filomesa.infrastructure.database.model_utils import ensure_utc_timezone as _ensure_utc_timezone
from filomesa.infrastructure.database.model_utils import utc_datetime_column as _utc_datetime_column


class ModelLeaseModel(SQLModel, table=True):
    """Current backend-owned lease for one authenticated owner and model."""

    __tablename__: ClassVar[str] = "model_leases"  # pyright: ignore[reportIncompatibleVariableOverride]  # SQLModel requires explicit table name overrides
    __table_args__ = (
        UniqueConstraint("user_id", "owner_id", "model_id", name="uq_model_leases_user_owner_model"),
        Index("ix_model_leases_expiry", "expires_at"),
    )

    lease_id: ModelLeaseId = Field(default_factory=generate_model_lease_id, primary_key=True)
    user_id: UserId = Field(
        sa_column=Column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True),
    )
    model_id: WireModelId = Field(sa_column=Column(String(512), nullable=False))
    owner_id: ModelLeaseOwnerId = Field(nullable=False)
    control_revision: ModelLeaseControlRevision = Field(nullable=False)
    expires_at: datetime = Field(sa_column=_utc_datetime_column())


event.listen(ModelLeaseModel, "load", _ensure_utc_timezone)


class ModelLeaseCommandModel(SQLModel, table=True):
    """Immutable response snapshot that makes acquire retry-safe."""

    __tablename__: ClassVar[str] = "model_lease_commands"  # pyright: ignore[reportIncompatibleVariableOverride]  # SQLModel requires explicit table name overrides
    __table_args__ = (
        UniqueConstraint(
            "user_id",
            "owner_id",
            "model_id",
            "command_id",
            name="uq_model_lease_commands_identity",
        ),
    )

    user_id: UserId = Field(
        sa_column=Column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True, nullable=False),
    )
    owner_id: ModelLeaseOwnerId = Field(primary_key=True)
    model_id: WireModelId = Field(sa_column=Column(String(512), primary_key=True, nullable=False))
    command_id: ModelLeaseCommandId = Field(primary_key=True)
    lease_id: ModelLeaseId = Field(nullable=False)
    control_revision: ModelLeaseControlRevision = Field(nullable=False)
    expires_at: datetime = Field(sa_column=_utc_datetime_column())


event.listen(ModelLeaseCommandModel, "load", _ensure_utc_timezone)


class ModelLeaseControlModel(SQLModel, table=True):
    """Monotonic invalidation fence for one authenticated user and model."""

    __tablename__: ClassVar[str] = "model_lease_controls"  # pyright: ignore[reportIncompatibleVariableOverride]  # SQLModel requires explicit table name overrides
    __table_args__ = (UniqueConstraint("user_id", "model_id", name="uq_model_lease_controls_user_model"),)

    user_id: UserId = Field(
        sa_column=Column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True, nullable=False),
    )
    model_id: WireModelId = Field(sa_column=Column(String(512), primary_key=True, nullable=False))
    control_revision: ModelLeaseControlRevision = Field(nullable=False)


class ModelLeaseProviderFailureModel(SQLModel, table=True):
    """Current provider-control failure state for one canonical model, independent of lease rows."""

    __tablename__: ClassVar[str] = "model_lease_provider_failures"  # pyright: ignore[reportIncompatibleVariableOverride]  # SQLModel requires explicit table name overrides

    model_id: WireModelId = Field(sa_column=Column(String(512), primary_key=True))
    state: ModelLeaseProviderFailureState = Field(sa_column=Column(String(32), nullable=False))
    updated_at: datetime = Field(sa_column=_utc_datetime_column())


event.listen(ModelLeaseProviderFailureModel, "load", _ensure_utc_timezone)
