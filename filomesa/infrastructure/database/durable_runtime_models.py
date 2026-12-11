"""Durable runtime persistence and operator control models."""

from datetime import UTC, datetime
from typing import Any, ClassVar

from sqlalchemy import (
    CheckConstraint,
    Column,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    String,
    UniqueConstraint,
    event,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlmodel import Field, SQLModel  # pyright: ignore[reportUnknownVariableType]

from filomesa.domain.value_objects.durable_runtime_contract import (
    CutoverState,
    DurableActionKind,
    DurableActionState,
    RuntimeHistoryStatus,
    RuntimeSelectionKind,
    SettlementEffect,
)
from filomesa.domain.value_objects.identifiers import (
    ActionFence,
    ActionId,
    ActionOwnerId,
    CutoverId,
    EpochTokenDigest,
    MessageId,
    RequestCorrelationId,
    SessionId,
    SessionRevision,
    SettlementGeneration,
    UserId,
    WriteEpochId,
)
from filomesa.domain.value_objects.json_types import JsonObject
from filomesa.domain.value_objects.runtime_cutover_identifiers import (
    ArtifactDigest,
    BackupIdentity,
    DeploymentIdentity,
    EnvironmentIdentity,
    MigrationIdentity,
    PreflightNonce,
    ReleaseGeneration,
    ReleaseIdentity,
    SchemaIdentity,
    TransitionGeneration,
)
from filomesa.infrastructure.database.model_lease_models import (
    ModelLeaseCommandModel,
    ModelLeaseControlModel,
    ModelLeaseModel,
)
from filomesa.infrastructure.database.model_utils import (
    ensure_utc_timezone as _ensure_utc_timezone,
)
from filomesa.infrastructure.database.model_utils import (
    utc_datetime_column as _utc_datetime_column,
)

__all__ = ["ModelLeaseCommandModel", "ModelLeaseControlModel", "ModelLeaseModel"]


class RuntimeWriteEpochModel(SQLModel, table=True):
    """Operator-owned epoch accepted by protected write triggers."""

    __tablename__: ClassVar[str] = "runtime_write_epochs"  # pyright: ignore[reportIncompatibleVariableOverride]  # SQLModel requires explicit table name overrides
    __table_args__ = (
        Index(
            "uq_runtime_write_epochs_one_active",
            "active",
            unique=True,
            postgresql_where=text("active"),
        ),
        CheckConstraint(
            "(active AND activated_at IS NOT NULL AND retired_at IS NULL) OR (NOT active)",
            name="ck_runtime_write_epochs_active_shape",
        ),
    )

    id: WriteEpochId = Field(primary_key=True)
    token_digest: EpochTokenDigest = Field(sa_column=Column(String(64), nullable=False, unique=True))
    release_identity: ReleaseIdentity = Field(max_length=160)
    release_generation: ReleaseGeneration
    active: bool = Field(default=False, nullable=False)
    activated_at: datetime | None = Field(default=None, sa_column=_utc_datetime_column(nullable=True))
    retired_at: datetime | None = Field(default=None, sa_column=_utc_datetime_column(nullable=True))
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC), sa_column=_utc_datetime_column())


event.listen(RuntimeWriteEpochModel, "load", _ensure_utc_timezone)


class ChatSessionSettlementModel(SQLModel, table=True):
    """Canonical settled revision and selection for one chat session."""

    __tablename__: ClassVar[str] = "chat_session_settlements"  # pyright: ignore[reportIncompatibleVariableOverride]  # SQLModel requires explicit table name overrides
    __table_args__ = (
        CheckConstraint(
            "(status = 'settled' AND settled_revision IS NOT NULL "
            "AND selection_kind IN ('empty', 'selected-leaf') "
            "AND ((selection_kind = 'empty' AND selected_message_id IS NULL) "
            "OR (selection_kind = 'selected-leaf' AND selected_message_id IS NOT NULL))) "
            "OR (status = 'unsettled' AND settled_revision IS NULL "
            "AND selection_kind IS NULL AND selected_message_id IS NULL "
            "AND settled_action_id IS NULL)",
            name="ck_chat_session_settlements_payload",
        ),
        ForeignKeyConstraint(
            ["session_id", "settled_action_id"],
            ["durable_chat_actions.session_id", "durable_chat_actions.id"],
            name="fk_chat_session_settlements_settled_action",
            ondelete="RESTRICT",
        ),
    )

    session_id: SessionId = Field(
        sa_column=Column(ForeignKey("chat_sessions.id", ondelete="CASCADE"), primary_key=True, nullable=False),
    )
    status: RuntimeHistoryStatus = Field(sa_column=Column(String(32), nullable=False))
    settled_revision: SessionRevision | None = Field(default=None)
    settlement_generation: SettlementGeneration = Field(default=1, ge=1)
    selection_kind: RuntimeSelectionKind | None = Field(default=None, sa_column=Column(String(32)))
    selected_message_id: MessageId | None = Field(
        default=None,
        sa_column=Column(ForeignKey("chat_messages.id", ondelete="SET NULL"), nullable=True),
    )
    settled_action_id: ActionId | None = Field(default=None)
    updated_at: datetime = Field(default_factory=lambda: datetime.now(UTC), sa_column=_utc_datetime_column())


event.listen(ChatSessionSettlementModel, "load", _ensure_utc_timezone)


class DurableChatActionModel(SQLModel, table=True):
    """Durable lifecycle and exact admission binding for one stream action."""

    __tablename__: ClassVar[str] = "durable_chat_actions"  # pyright: ignore[reportIncompatibleVariableOverride]  # SQLModel requires explicit table name overrides
    __table_args__ = (
        UniqueConstraint(
            "user_id",
            "request_correlation_id",
            name="uq_durable_chat_actions_user_correlation",
        ),
        UniqueConstraint(
            "session_id",
            "id",
            name="uq_durable_chat_actions_session_id_id",
        ),
        Index(
            "uq_durable_chat_actions_one_active_session",
            "session_id",
            unique=True,
            postgresql_where=text("state IN ('open', 'claimed', 'stop-requested')"),
        ),
        Index("ix_durable_chat_actions_expiry", "state", "claim_deadline", "lease_deadline"),
        CheckConstraint(
            "(kind IN ('send', 'edit-submit', 'resend') AND settlement_effect = 'history-blocking') "
            "OR (kind IN ('regenerate', 'continue') AND settlement_effect = 'tree-stable')",
            name="ck_durable_chat_actions_kind_effect",
        ),
        CheckConstraint(
            "(settlement_effect = 'history-blocking' AND opened_revision = base_revision + 1) "
            "OR (settlement_effect = 'tree-stable' AND opened_revision = base_revision)",
            name="ck_durable_chat_actions_revision_effect",
        ),
        CheckConstraint(
            "(fallback_selection_kind = 'empty' AND fallback_message_id IS NULL) "
            "OR (fallback_selection_kind = 'selected-leaf' AND fallback_message_id IS NOT NULL)",
            name="ck_durable_chat_actions_fallback",
        ),
        CheckConstraint(
            "(state = 'open' AND claim_owner_id IS NULL AND fence IS NULL "
            "AND lease_deadline IS NULL AND stop_requested_at IS NULL AND terminal_result IS NULL) "
            "OR (state = 'claimed' AND claim_owner_id IS NOT NULL AND fence IS NOT NULL "
            "AND lease_deadline IS NOT NULL AND stop_requested_at IS NULL AND terminal_result IS NULL) "
            "OR (state = 'stop-requested' AND claim_owner_id IS NOT NULL AND fence IS NOT NULL "
            "AND lease_deadline IS NOT NULL AND stop_requested_at IS NOT NULL AND terminal_result IS NULL) "
            "OR (state IN ('closed', 'expired') AND terminal_result IS NOT NULL)",
            name="ck_durable_chat_actions_claim_shape",
        ),
    )

    id: ActionId = Field(primary_key=True)
    request_correlation_id: RequestCorrelationId
    session_id: SessionId = Field(
        sa_column=Column(ForeignKey("chat_sessions.id", ondelete="CASCADE"), nullable=False, index=True),
    )
    user_id: UserId = Field(
        sa_column=Column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True),
    )
    kind: DurableActionKind = Field(sa_column=Column(String(48), nullable=False))
    settlement_effect: SettlementEffect = Field(sa_column=Column(String(48), nullable=False))
    target: dict[str, Any] = Field(sa_column=Column(JSONB, nullable=False))
    target_digest: str = Field(sa_column=Column(String(64), nullable=False))
    assistant_message_id: MessageId
    base_revision: SessionRevision
    opened_revision: SessionRevision
    fallback_selection_kind: RuntimeSelectionKind = Field(sa_column=Column(String(32), nullable=False))
    fallback_message_id: MessageId | None = Field(default=None)
    state: DurableActionState = Field(sa_column=Column(String(32), nullable=False))
    claim_deadline: datetime = Field(sa_column=_utc_datetime_column())
    claim_owner_id: ActionOwnerId | None = Field(default=None)
    fence: ActionFence | None = Field(default=None, ge=1)
    lease_deadline: datetime | None = Field(default=None, sa_column=_utc_datetime_column(nullable=True))
    stop_requested_at: datetime | None = Field(default=None, sa_column=_utc_datetime_column(nullable=True))
    terminal_result: JsonObject | None = Field(default=None, sa_column=Column(JSONB))
    write_epoch_id: WriteEpochId = Field(
        sa_column=Column(ForeignKey("runtime_write_epochs.id"), nullable=False),
    )
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC), sa_column=_utc_datetime_column())
    updated_at: datetime = Field(default_factory=lambda: datetime.now(UTC), sa_column=_utc_datetime_column())


event.listen(DurableChatActionModel, "load", _ensure_utc_timezone)


class RuntimeCutoverModel(SQLModel, table=True):
    """Operator-owned ordered cutover ledger."""

    __tablename__: ClassVar[str] = "runtime_cutovers"  # pyright: ignore[reportIncompatibleVariableOverride]  # SQLModel requires explicit table name overrides
    __table_args__ = (
        UniqueConstraint(
            "environment_identity",
            "migration_identity",
            name="uq_runtime_cutovers_environment_migration",
        ),
        CheckConstraint(
            "(state = 'superseded' AND superseded_by IS NOT NULL) OR (state <> 'superseded' AND superseded_by IS NULL)",
            name="ck_runtime_cutovers_superseded_shape",
        ),
    )

    id: CutoverId = Field(primary_key=True)
    state: CutoverState = Field(sa_column=Column(String(48), nullable=False))
    environment_identity: EnvironmentIdentity = Field(max_length=160)
    deployment_identity: DeploymentIdentity = Field(max_length=160)
    migration_identity: MigrationIdentity = Field(max_length=160)
    schema_identity: SchemaIdentity = Field(max_length=160)
    release_identity: ReleaseIdentity = Field(max_length=160)
    release_generation: ReleaseGeneration
    transition_generation: TransitionGeneration
    proof: dict[str, Any] = Field(default_factory=dict, sa_column=Column(JSONB, nullable=False))
    superseded_by: CutoverId | None = Field(
        default=None,
        sa_column=Column(ForeignKey("runtime_cutovers.id"), nullable=True),
    )
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC), sa_column=_utc_datetime_column())
    updated_at: datetime = Field(default_factory=lambda: datetime.now(UTC), sa_column=_utc_datetime_column())


event.listen(RuntimeCutoverModel, "load", _ensure_utc_timezone)


class RuntimePreflightArtifactModel(SQLModel, table=True):
    """One-shot, exact-lifetime migration preflight proof."""

    __tablename__: ClassVar[str] = "runtime_preflight_artifacts"  # pyright: ignore[reportIncompatibleVariableOverride]  # SQLModel requires explicit table name overrides
    __table_args__ = (
        CheckConstraint(
            "expires_at = issued_at + interval '900 seconds'",
            name="ck_runtime_preflight_exact_lifetime",
        ),
    )

    nonce: PreflightNonce = Field(primary_key=True, max_length=160)
    cutover_id: CutoverId = Field(
        sa_column=Column(ForeignKey("runtime_cutovers.id", ondelete="CASCADE"), nullable=False),
    )
    artifact_digest: ArtifactDigest = Field(sa_column=Column(String(64), nullable=False))
    backup_identity: BackupIdentity = Field(max_length=160)
    environment_identity: EnvironmentIdentity = Field(max_length=160)
    deployment_identity: DeploymentIdentity = Field(max_length=160)
    migration_identity: MigrationIdentity = Field(max_length=160)
    schema_identity: SchemaIdentity = Field(max_length=160)
    issued_at: datetime = Field(sa_column=_utc_datetime_column())
    expires_at: datetime = Field(sa_column=_utc_datetime_column())
    consumed_at: datetime | None = Field(default=None, sa_column=_utc_datetime_column(nullable=True))


event.listen(RuntimePreflightArtifactModel, "load", _ensure_utc_timezone)
