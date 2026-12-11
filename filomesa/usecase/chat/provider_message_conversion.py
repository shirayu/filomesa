"""Single conversion point from persisted/wire message parts to provider-bound messages."""

from __future__ import annotations

from collections.abc import Sequence

from filomesa.domain.entities.chat_message import ChatMessage
from filomesa.domain.entities.media_asset import MediaVariant
from filomesa.domain.errors.codes import ValidationErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface
from filomesa.domain.services.media_representation import select_media_variant
from filomesa.domain.services.media_storage import MediaStorageInterface
from filomesa.domain.value_objects.content_part import (
    ContentPart,
    DecisionInputPart,
    DecisionOutputPart,
    ImagePart,
    InputAudioPart,
)
from filomesa.domain.value_objects.identifiers import MediaAssetId, UserId
from filomesa.domain.value_objects.media_asset import MediaAssetState, MediaPurpose, MediaRepresentation
from filomesa.domain.value_objects.media_constraints import IMAGE_TOTAL_MAX_BYTES
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.domain.value_objects.provider_message import (
    ProviderAudioPart,
    ProviderImagePart,
    ProviderMessage,
    ProviderMessagePart,
)


class ProviderMediaResolver:
    """Reads owner-scoped asset bytes inside an already-open unit of work."""

    def __init__(self, uow: UnitOfWorkInterface, storage: MediaStorageInterface, user_id: UserId) -> None:
        self._uow = uow
        self._storage = storage
        self._user_id = user_id

    async def resolve(self, part: ImagePart | InputAudioPart) -> ProviderImagePart | ProviderAudioPart:
        representation = MediaRepresentation.DISPLAY if isinstance(part, ImagePart) else MediaRepresentation.DOWNLOAD
        asset = await self._uow.media_asset_lock.get_by_id_for_update(self._user_id, part.media_asset_id)
        if asset is None:
            raise AppException(
                ValidationErrorCode.FIELD_INVALID,
                f"Media asset {part.media_asset_id} not found or access denied",
            )
        variant = select_media_variant(asset, representation)
        data = await self._storage.get(variant.storage_key)
        if isinstance(part, ImagePart):
            return ProviderImagePart(data=data, content_type=variant.content_type)
        return ProviderAudioPart(data=data, content_type=variant.content_type)

    async def resolve_image_assets(self, media_asset_ids: Sequence[MediaAssetId]) -> list[ProviderImagePart]:
        """Resolve owner-scoped vision assets; ineligible assets and oversized sets are rejected before any read."""
        variants: list[MediaVariant] = []
        for media_asset_id in media_asset_ids:
            asset = await self._uow.media_asset_lock.get_by_id_for_update(self._user_id, media_asset_id)
            if (
                asset is None
                or asset.purpose is not MediaPurpose.VISION
                or asset.state not in {MediaAssetState.TEMPORARY, MediaAssetState.PERSISTENT}
            ):
                raise AppException(
                    ValidationErrorCode.FIELD_INVALID,
                    f"Image asset {media_asset_id} not found or access denied",
                )
            variants.append(select_media_variant(asset, MediaRepresentation.DISPLAY))
        if sum(variant.size_bytes for variant in variants) > IMAGE_TOTAL_MAX_BYTES:
            raise AppException(ValidationErrorCode.FIELD_INVALID, "The images exceed the total size limit")
        return [
            ProviderImagePart(data=await self._storage.get(variant.storage_key), content_type=variant.content_type)
            for variant in variants
        ]


async def build_provider_message(
    *,
    role: MessageRole,
    # lint: primitive-type-exempt - provider payload text, not the search-index SearchIndexText value
    text_content: str,
    parts: Sequence[ContentPart],
    resolver: ProviderMediaResolver | None,
) -> ProviderMessage:
    """Convert one message's parts; media is resolved, other parts pass through, Decision parts are rejected."""
    provider_parts: list[ProviderMessagePart] = []
    for part in parts:
        if isinstance(part, ImagePart | InputAudioPart):
            if resolver is None:
                raise AppException(
                    ValidationErrorCode.FIELD_INVALID,
                    f"Media part {part.id} cannot be resolved without an owner",
                )
            provider_parts.append(await resolver.resolve(part))
        elif isinstance(part, DecisionInputPart | DecisionOutputPart):
            # Callers drop Decision messages first; reaching here would send search-index words as chat context.
            raise AppException(ValidationErrorCode.FIELD_INVALID, f"Decision part {part.id} is not provider content")
        else:
            provider_parts.append(part)
    return ProviderMessage(role=role, text_content=text_content, parts=provider_parts)


def exclude_decision_messages(messages: Sequence[ChatMessage]) -> list[ChatMessage]:
    """Drop whole Decision messages: Decision content is display and storage content, not implicit chat context."""
    return [
        message
        for message in messages
        if not any(isinstance(part, DecisionInputPart | DecisionOutputPart) for part in message.parts)
    ]


async def build_provider_messages(
    uow: UnitOfWorkInterface,
    storage: MediaStorageInterface,
    messages: Sequence[ChatMessage],
    user_id: UserId,
) -> list[ProviderMessage]:
    """Convert persisted-shape messages for the provider, resolving media in one transaction.

    Decision messages are excluded before any mapping or media resolution, so neither their parts nor
    attachments nor search-index text can reach the provider.
    """
    messages = exclude_decision_messages(messages)
    async with uow:
        resolver = ProviderMediaResolver(uow, storage, user_id)
        return [
            await build_provider_message(
                role=message.role,
                text_content=message.text_content,
                parts=message.parts,
                resolver=resolver,
            )
            for message in messages
        ]
