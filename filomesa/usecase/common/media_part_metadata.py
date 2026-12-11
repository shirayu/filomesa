"""Owner-scoped asset metadata lookup for message responses.

Image and input-audio parts are references to a stored media asset. The asset owns the
filename and original size, so use cases attach them to responses through this lookup
instead of reading copies stored on the parts.
"""

from collections.abc import Iterable

from filomesa.domain.entities.chat_message import ChatMessage
from filomesa.domain.errors.codes import ServerErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface
from filomesa.domain.value_objects.content_part import ImagePart, InputAudioPart
from filomesa.domain.value_objects.identifiers import MediaAssetId, UserId
from filomesa.domain.value_objects.media_asset import MediaAssetPartMetadata

MediaPartMetadataMap = dict[MediaAssetId, MediaAssetPartMetadata]


def referenced_part_asset_ids(messages: Iterable[ChatMessage]) -> list[MediaAssetId]:
    """Return unique image/input-audio asset IDs in first-seen order."""
    ordered: dict[MediaAssetId, None] = {}
    for message in messages:
        for part in message.parts:
            if isinstance(part, (ImagePart, InputAudioPart)):
                ordered.setdefault(part.media_asset_id, None)
    return list(ordered)


async def load_media_part_metadata(
    uow: UnitOfWorkInterface,
    owner_user_id: UserId,
    messages: Iterable[ChatMessage],
) -> MediaPartMetadataMap:
    """Load metadata for every image/input-audio part using an already-active unit of work.

    Raises INTERNAL_ERROR when a persisted part references a missing or foreign asset:
    the response cannot be built without fabricating metadata.
    """
    media_asset_ids = referenced_part_asset_ids(messages)
    if not media_asset_ids:
        return {}
    metadata = await uow.media_asset.get_part_metadata_by_ids(owner_user_id, media_asset_ids)
    missing = [media_asset_id for media_asset_id in media_asset_ids if media_asset_id not in metadata]
    if missing:
        missing_list = ", ".join(str(media_asset_id) for media_asset_id in missing)
        raise AppException(
            ServerErrorCode.INTERNAL_ERROR,
            f"Persisted message references missing media assets: {missing_list}",
        )
    return metadata
