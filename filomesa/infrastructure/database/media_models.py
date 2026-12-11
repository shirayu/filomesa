"""Logical media asset persistence models."""

from datetime import UTC, datetime
from enum import StrEnum
from typing import Any, ClassVar

from sqlalchemy import CheckConstraint, Column, Enum, ForeignKey, ForeignKeyConstraint, Index, UniqueConstraint, event
from sqlalchemy.dialects.postgresql import JSONB
from sqlmodel import Field, SQLModel

from filomesa.domain.value_objects.identifiers import (
    ByteSize,
    MediaAssetId,
    MessageId,
    PartId,
    UserId,
    generate_media_asset_id,
)
from filomesa.domain.value_objects.media_asset import (
    MediaAssetState,
    MediaProcessingSource,
    MediaPurpose,
    MediaSource,
    MediaVariantKind,
)
from filomesa.infrastructure.database.model_utils import ensure_utc_timezone as _ensure_utc_timezone
from filomesa.infrastructure.database.model_utils import utc_datetime_column as _utc_datetime_column


def _enum_column[T: StrEnum](enum_type: type[T]) -> Column[Any]:
    return Column(Enum(enum_type, values_callable=_enum_values), nullable=False)


def _enum_values(members: type[StrEnum]) -> list[str]:
    return [member.value for member in members]


class MediaAssetModel(SQLModel, table=True):
    __tablename__: ClassVar[str] = "media_assets"  # pyright: ignore[reportIncompatibleVariableOverride]  # SQLModel requires explicit table name
    __table_args__ = (
        UniqueConstraint("id", "purpose", name="uq_media_assets_id_purpose"),
        Index("idx_media_assets_owner_created", "owner_user_id", "created_at", "id"),
        Index("idx_media_assets_state_expires", "state", "expires_at"),
        Index("idx_media_assets_orphan_candidates", "state", "unreferenced_since", "id"),
        Index("idx_media_assets_orphan_claims", "state", "orphan_cleanup_claimed_at", "id"),
        CheckConstraint(
            "(state = 'temporary' AND expires_at IS NOT NULL) OR (state <> 'temporary' AND expires_at IS NULL)",
            name="ck_media_assets_state_expiry",
        ),
    )

    id: MediaAssetId = Field(default_factory=generate_media_asset_id, primary_key=True)
    owner_user_id: UserId = Field(
        sa_column=Column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    )
    source: MediaSource = Field(sa_column=_enum_column(MediaSource))
    purpose: MediaPurpose = Field(sa_column=_enum_column(MediaPurpose))
    processing_source: MediaProcessingSource = Field(sa_column=_enum_column(MediaProcessingSource))
    state: MediaAssetState = Field(sa_column=_enum_column(MediaAssetState))
    original_filename: str | None = Field(default=None, max_length=255)
    source_size_bytes: ByteSize | None = Field(default=None, ge=0)
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC), sa_column=_utc_datetime_column())
    expires_at: datetime | None = Field(default=None, sa_column=_utc_datetime_column(nullable=True))
    unreferenced_since: datetime | None = Field(default=None, sa_column=_utc_datetime_column(nullable=True))
    orphan_cleanup_claimed_at: datetime | None = Field(default=None, sa_column=_utc_datetime_column(nullable=True))


event.listen(MediaAssetModel, "load", _ensure_utc_timezone)


class MediaVariantModel(SQLModel, table=True):
    __tablename__: ClassVar[str] = "media_variants"  # pyright: ignore[reportIncompatibleVariableOverride]  # SQLModel requires explicit table name
    __table_args__ = (
        ForeignKeyConstraint(
            ["media_asset_id", "purpose"],
            ["media_assets.id", "media_assets.purpose"],
            ondelete="CASCADE",
            name="fk_media_variants_asset_purpose",
        ),
        CheckConstraint(
            "purpose = 'vision' OR kind = 'original'",
            name="ck_media_variants_purpose_kind",
        ),
    )

    media_asset_id: MediaAssetId = Field(primary_key=True)
    purpose: MediaPurpose = Field(sa_column=_enum_column(MediaPurpose))
    kind: MediaVariantKind = Field(
        sa_column=Column(
            Enum(MediaVariantKind, values_callable=_enum_values),
            primary_key=True,
            nullable=False,
        )
    )
    storage_key: str = Field(unique=True, max_length=1024)
    content_type: str = Field(max_length=255)
    size_bytes: ByteSize = Field(ge=0)
    image_properties: dict[str, Any] | None = Field(default=None, sa_column=Column(JSONB))
    audio_properties: dict[str, Any] | None = Field(default=None, sa_column=Column(JSONB))


class ChatMessageMediaAssetModel(SQLModel, table=True):
    __tablename__: ClassVar[str] = "chat_message_media_assets"  # pyright: ignore[reportIncompatibleVariableOverride]  # SQLModel requires explicit table name
    __table_args__ = (
        UniqueConstraint("chat_message_id", "part_id", name="uq_chat_message_media_assets_message_part"),
        Index("idx_chat_message_media_assets_asset_id", "media_asset_id"),
    )

    chat_message_id: MessageId = Field(
        sa_column=Column(ForeignKey("chat_messages.id", ondelete="CASCADE"), primary_key=True, nullable=False)
    )
    part_id: PartId = Field(primary_key=True)
    media_asset_id: MediaAssetId = Field(
        sa_column=Column(ForeignKey("media_assets.id", ondelete="RESTRICT"), nullable=False)
    )
