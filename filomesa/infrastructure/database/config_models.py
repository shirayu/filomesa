"""Configuration-related SQLModel database models."""

from datetime import UTC, datetime
from typing import ClassVar

from sqlalchemy import CheckConstraint, Column, Index, String, event
from sqlmodel import Field, SQLModel

from filomesa.domain.constants import SystemConfigDefaults
from filomesa.domain.value_objects.identifiers import DurationSeconds, EpochTokenDigest
from filomesa.domain.value_objects.installation import InstallationStatus
from filomesa.domain.value_objects.setup_claim import SetupClaimStatus
from filomesa.infrastructure.database.model_utils import (
    ensure_utc_timezone as _ensure_utc_timezone,
)
from filomesa.infrastructure.database.model_utils import (
    utc_datetime_column as _utc_datetime_column,
)


class SystemConfig(SQLModel, table=True):
    """System configuration model for storing application settings."""

    __tablename__: ClassVar[str] = "system_config"  # pyright: ignore[reportIncompatibleVariableOverride]  # SQLModel requires explicit table name overrides

    id: int = Field(default=1, primary_key=True)  # Always 1 - singleton pattern
    config_json: str = Field(default="{}")


event.listen(SystemConfig, "load", _ensure_utc_timezone)


class InstallationStateModel(SQLModel, table=True):
    """Database singleton recording whether setup has completed."""

    __tablename__: ClassVar[str] = "installation_state"  # pyright: ignore[reportIncompatibleVariableOverride]  # SQLModel requires explicit table name overrides
    __table_args__ = (
        CheckConstraint("id = 1", name="ck_installation_state_singleton"),
        CheckConstraint(
            "(status = 'PENDING' AND completed_at IS NULL) OR (status = 'COMPLETED' AND completed_at IS NOT NULL)",
            name="ck_installation_state_completion_shape",
        ),
        CheckConstraint("status IN ('PENDING', 'COMPLETED')", name="ck_installation_state_status"),
    )

    id: int = Field(default=1, primary_key=True)
    status: InstallationStatus = Field(
        default=InstallationStatus.PENDING,
        sa_column=Column(String(16), nullable=False),
    )
    completed_at: datetime | None = Field(default=None, sa_column=_utc_datetime_column(nullable=True))
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC), sa_column=_utc_datetime_column())


event.listen(InstallationStateModel, "load", _ensure_utc_timezone)


class SetupClaimModel(SQLModel, table=True):
    """Database singleton recording the current setup claim generation."""

    __tablename__: ClassVar[str] = "setup_claims"  # pyright: ignore[reportIncompatibleVariableOverride]  # SQLModel requires explicit table name overrides
    __table_args__ = (
        CheckConstraint("id = 1", name="ck_setup_claims_singleton"),
        CheckConstraint(
            "(status = 'CONSUMED' AND consumed_at IS NOT NULL) OR (status != 'CONSUMED' AND consumed_at IS NULL)",
            name="ck_setup_claims_consumption_shape",
        ),
        CheckConstraint("status IN ('ACTIVE', 'CONSUMED', 'SUPERSEDED')", name="ck_setup_claims_status"),
        CheckConstraint("failed_attempts >= 0", name="ck_setup_claims_failed_attempts_non_negative"),
    )

    id: int = Field(default=1, primary_key=True)
    generation: int = Field(nullable=False)
    token_digest: EpochTokenDigest = Field(sa_column=Column(String(64), nullable=False))
    status: SetupClaimStatus = Field(
        default=SetupClaimStatus.ACTIVE,
        sa_column=Column(String(16), nullable=False),
    )
    failed_attempts: int = Field(default=0)
    issued_at: datetime = Field(sa_column=_utc_datetime_column())
    expires_at: datetime = Field(sa_column=_utc_datetime_column())
    consumed_at: datetime | None = Field(default=None, sa_column=_utc_datetime_column(nullable=True))


event.listen(SetupClaimModel, "load", _ensure_utc_timezone)


class ProviderConfig(SQLModel, table=True):
    """Provider configuration model."""

    __tablename__: ClassVar[str] = "provider_configs"  # pyright: ignore[reportIncompatibleVariableOverride]  # SQLModel requires explicit table name overrides
    __table_args__ = (Index("idx_provider_configs_is_active", "is_active"),)

    id: str = Field(primary_key=True, max_length=64)
    name: str = Field(max_length=128)
    provider_type: str = Field(max_length=64)
    base_url: str = Field(max_length=512)
    api_key: str | None = Field(default=None, max_length=1024)
    timeout_seconds: DurationSeconds = Field(default=SystemConfigDefaults.LLM_PROVIDER_TIMEOUT)
    model_management_url: str | None = Field(default=None, max_length=512)
    stream_first_token_timeout_seconds: DurationSeconds = Field(
        default=SystemConfigDefaults.LLM_PROVIDER_STREAM_FIRST_TOKEN_TIMEOUT
    )
    stream_inter_chunk_timeout_seconds: DurationSeconds = Field(
        default=SystemConfigDefaults.LLM_PROVIDER_STREAM_INTER_CHUNK_TIMEOUT
    )
    stream_model_load_timeout_seconds: DurationSeconds = Field(
        default=SystemConfigDefaults.LLM_PROVIDER_STREAM_MODEL_LOAD_TIMEOUT
    )
    is_active: bool = Field(default=True)
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC), sa_column=_utc_datetime_column())
    updated_at: datetime = Field(default_factory=lambda: datetime.now(UTC), sa_column=_utc_datetime_column())


event.listen(ProviderConfig, "load", _ensure_utc_timezone)
