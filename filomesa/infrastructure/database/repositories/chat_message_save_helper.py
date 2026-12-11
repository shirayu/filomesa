"""Internal helper functions for saving chat messages in SqlAlchemy."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any, cast

from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import select

from filomesa.domain.entities.chat_message import ChatMessage as DomainChatMessage
from filomesa.domain.errors.codes import ValidationErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.content_part import ImagePart, InputAudioPart, OutputAudioPart
from filomesa.domain.value_objects.identifiers import MediaAssetId, UserId, format_byte_size
from filomesa.domain.value_objects.media_asset import MediaAssetState, MediaPurpose
from filomesa.domain.value_objects.media_constraints import (
    IMAGE_TOTAL_MAX_BYTES,
    INLINE_MEDIA_THRESHOLD_BYTES,
    audio_provider_format,
)
from filomesa.infrastructure.database.media_models import ChatMessageMediaAssetModel, MediaAssetModel
from filomesa.infrastructure.database.models import ChatMessage as InfraChatMessage
from filomesa.infrastructure.database.models import MessageRole as InfraMessageRole
from filomesa.infrastructure.database.repositories.chat_message_convert import convert_message_to_domain_entity

# Parts whose media_asset_id is subject to purpose/content-type validation.
# SaveChatMessageRequest only accepts these two part kinds with a media_asset_id;
# other ContentPart kinds never reach save_message_internal (see chat.py request schema).
_VALIDATED_ASSET_PART_TYPES = (ImagePart, InputAudioPart, OutputAudioPart)


def _extract_referenced_assets(
    parts: list[Any],
) -> list[tuple[MediaAssetId, ImagePart | InputAudioPart | OutputAudioPart]]:
    """Extract referenced media_asset_id together with the owning part for contract validation."""
    referenced_assets: list[tuple[MediaAssetId, ImagePart | InputAudioPart | OutputAudioPart]] = []
    for part in parts:
        media_asset_id = getattr(part, "media_asset_id", None)
        if media_asset_id and isinstance(part, _VALIDATED_ASSET_PART_TYPES):
            referenced_assets.append((media_asset_id, part))
    return referenced_assets


def _validate_part_against_asset(
    part: ImagePart | InputAudioPart | OutputAudioPart,
    db_asset: MediaAssetModel,
    original_variant_content_type: str,
) -> None:
    """Validate that a part's declared kind/metadata matches the canonical registered asset."""
    if isinstance(part, ImagePart):
        if db_asset.purpose is not MediaPurpose.VISION:
            raise AppException(
                ValidationErrorCode.FIELD_INVALID,
                f"Media asset {db_asset.id} is not a vision asset",
            )
        if part.media_type != original_variant_content_type:
            raise AppException(
                ValidationErrorCode.FIELD_INVALID,
                f"Image part media_type does not match the registered media asset {db_asset.id}",
            )
        return

    if db_asset.purpose is not MediaPurpose.AUDIO:
        raise AppException(
            ValidationErrorCode.FIELD_INVALID,
            f"Media asset {db_asset.id} is not an audio asset",
        )
    if part.media_type != original_variant_content_type:
        raise AppException(
            ValidationErrorCode.FIELD_INVALID,
            f"Audio part media_type does not match the registered media asset {db_asset.id}",
        )
    if isinstance(part, OutputAudioPart):
        return
    if part.format != audio_provider_format(original_variant_content_type):
        raise AppException(
            ValidationErrorCode.FIELD_INVALID,
            f"Audio part format does not match the registered media asset {db_asset.id}",
        )


async def _validate_and_persist_single_asset(
    db: AsyncSession,
    asset_id: MediaAssetId,
    user_id: UserId,
    parts: list[ImagePart | InputAudioPart | OutputAudioPart],
) -> int:
    """Validate a single media asset ownership, state, expiry and part contract; return its size."""
    from filomesa.domain.value_objects.media_asset import MediaVariantKind
    from filomesa.infrastructure.database.media_models import MediaVariantModel

    stmt = select(MediaAssetModel).where(cast(Any, MediaAssetModel.id) == asset_id).with_for_update()
    res = await db.execute(stmt)
    db_asset = res.scalar_one_or_none()
    if db_asset is None:
        raise AppException(
            ValidationErrorCode.FIELD_INVALID,
            f"Media asset {asset_id} not found",
        )

    _validate_asset_state(db_asset, asset_id, user_id)

    # Sum variant size for vision payload size check
    original_v, chosen_v = await _load_asset_variants(db, asset_id, MediaVariantModel, MediaVariantKind)

    for part in parts:
        _validate_part_against_asset(part, db_asset, original_v.content_type)

    size = chosen_v.size_bytes if (chosen_v and chosen_v.size_bytes < INLINE_MEDIA_THRESHOLD_BYTES) else 0

    # Make asset persistent and clear expires_at; no-op when already persistent.
    db_asset.state = MediaAssetState.PERSISTENT
    db_asset.expires_at = None
    db_asset.unreferenced_since = None

    return size


def _validate_asset_state(db_asset: MediaAssetModel, asset_id: MediaAssetId, user_id: UserId) -> None:
    if db_asset.owner_user_id != user_id:
        raise AppException(ValidationErrorCode.FIELD_INVALID, f"Media asset {asset_id} ownership mismatch")
    if db_asset.state not in (MediaAssetState.TEMPORARY, MediaAssetState.PERSISTENT):
        raise AppException(
            ValidationErrorCode.FIELD_INVALID,
            f"Media asset {asset_id} is in an invalid state: {db_asset.state}",
        )
    if db_asset.expires_at and db_asset.expires_at < datetime.now(UTC):
        raise AppException(ValidationErrorCode.FIELD_INVALID, f"Media asset {asset_id} has expired")


async def _load_asset_variants(
    db: AsyncSession,
    asset_id: MediaAssetId,
    variant_model: Any,
    variant_kind: Any,
) -> tuple[Any, Any]:
    v_stmt = select(variant_model).where(variant_model.media_asset_id == asset_id)
    v_res = await db.execute(v_stmt)
    variants = v_res.scalars().all()
    resized_v = next((v for v in variants if v.kind == variant_kind.RESIZED), None)
    original_v = next((v for v in variants if v.kind == variant_kind.ORIGINAL), None)
    if original_v is None:  # pragma: no cover - domain invariant excludes malformed persisted assets
        raise AppException(
            ValidationErrorCode.FIELD_INVALID,
            f"Media asset {asset_id} is missing its original variant",
        )
    return original_v, resized_v or original_v


async def _lock_and_validate_assets(
    db: AsyncSession,
    referenced_assets: list[tuple[MediaAssetId, ImagePart | InputAudioPart | OutputAudioPart]],
    user_id: UserId,
) -> int:
    """Lock and validate owned assets against their referencing parts; return the total image byte size."""
    parts_by_asset_id: dict[MediaAssetId, list[ImagePart | InputAudioPart | OutputAudioPart]] = {}
    for asset_id, part in referenced_assets:
        parts_by_asset_id.setdefault(asset_id, []).append(part)

    # lint: primitive-type-exempt - sorting representation
    unique_asset_ids = sorted(parts_by_asset_id, key=lambda x: str(x))

    total_size = 0
    for asset_id in unique_asset_ids:
        size = await _validate_and_persist_single_asset(db, asset_id, user_id, parts_by_asset_id[asset_id])
        total_size += size
    return total_size


def _validate_message_fields(message: DomainChatMessage) -> None:
    """Validate that required fields on ChatMessage are populated."""
    if message.id is None:
        raise ValueError("Message ID cannot be None")
    if message.session_id is None:
        raise ValueError("Session ID cannot be None")
    if message.user_id is None:
        raise ValueError("User ID cannot be None")
    if message.created_at is None:
        raise ValueError("Created at cannot be None")


async def save_message_internal(db: AsyncSession, message: DomainChatMessage) -> DomainChatMessage:
    """Save a chat message to storage (internal use only)."""
    _validate_message_fields(message)

    message_id = message.id
    session_id = message.session_id
    user_id = message.user_id
    created_at = message.created_at

    assert message_id is not None
    assert session_id is not None
    assert user_id is not None
    assert created_at is not None

    # 1. Extract referenced assets
    referenced_assets = _extract_referenced_assets(message.parts)

    if referenced_assets:
        from filomesa.domain.errors.codes import MediaErrorCode

        # 2, 3 & 4. Lock, validate (purpose/content-type/format contract), and compute total size
        total_size = await _lock_and_validate_assets(db, referenced_assets, user_id)

        if total_size > IMAGE_TOTAL_MAX_BYTES:
            raise AppException(
                MediaErrorCode.PAYLOAD_TOO_LARGE,
                f"Total image payload size exceeds {format_byte_size(IMAGE_TOTAL_MAX_BYTES)} limit",
            )

    parts_list = [p.model_dump(mode="json") for p in message.parts]

    gen_request_dict: dict[str, Any] | None = (
        message.generation_request.model_dump(mode="json", exclude_none=True) if message.generation_request else None
    )
    gen_result_dict: dict[str, Any] | None = (
        message.generation_result.model_dump(mode="json", exclude_none=True) if message.generation_result else None
    )
    gen_telemetry_dict: dict[str, Any] | None = (
        message.generation_telemetry.model_dump(mode="json", exclude_none=True)
        if message.generation_telemetry
        else None
    )

    infra_message = InfraChatMessage(
        id=message_id,
        session_id=session_id,
        user_id=user_id,
        role=InfraMessageRole(message.role.value),
        parts=parts_list,
        text_content=message.text_content,
        continuation_source_message_id=message.continuation_source_message_id,
        deleted_source_message_id=message.deleted_source_message_id,
        deleted_source_replay_snapshot=(
            # No exclude_none: semantic part dicts must round-trip exactly for replay comparison.
            message.deleted_source_replay_snapshot.model_dump(mode="json")
            if message.deleted_source_replay_snapshot
            else None
        ),
        edited_source_message_id=message.edited_source_message_id,
        parent_chat_message_id=message.parent_chat_message_id,
        created_at=created_at,
        generation_request=gen_request_dict,
        generation_result=gen_result_dict,
        generation_telemetry=gen_telemetry_dict,
    )
    db.add(infra_message)

    # 5. Insert chat_message_media_assets reference rows in ascending order of (media_asset_id, part_id)
    if referenced_assets:
        sorted_refs = sorted(referenced_assets, key=lambda x: (str(x[0]), str(x[1].id)))
        for asset_id, part in sorted_refs:
            assoc = ChatMessageMediaAssetModel(
                chat_message_id=message_id,
                part_id=part.id,
                media_asset_id=asset_id,
            )
            db.add(assoc)

    return convert_message_to_domain_entity(infra_message)
