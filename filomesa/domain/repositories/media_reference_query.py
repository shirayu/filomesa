"""Media reference query repository interface."""

from typing import Protocol, runtime_checkable

from filomesa.domain.value_objects.identifiers import MediaAssetId, SessionId, UserId
from filomesa.domain.value_objects.media_object_key import MediaObjectKey
from filomesa.domain.value_objects.media_reference import MediaReference


@runtime_checkable
class MediaReferenceQueryRepositoryInterface(Protocol):
    """Read active message media references without exposing persistence layout."""

    async def find_media_references(
        self,
        user_id: UserId,
        media_asset_id: MediaAssetId,
    ) -> list[MediaReference]:
        """Return the chat sessions/messages that reference one media asset."""
        ...  # pragma: no cover

    async def find_media_keys_for_session(self, user_id: UserId, session_id: SessionId) -> set[MediaObjectKey]:
        """Return storage keys referenced by messages in one owned session."""
        ...  # pragma: no cover
