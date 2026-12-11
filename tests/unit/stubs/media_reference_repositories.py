"""Stub media reference repository for tests."""

from filomesa.domain.repositories.media_reference_query import MediaReferenceQueryRepositoryInterface
from filomesa.domain.value_objects.identifiers import MediaAssetId, SessionId, UserId
from filomesa.domain.value_objects.media_object_key import MediaObjectKey
from filomesa.domain.value_objects.media_reference import MediaReference


class StubMediaReferenceQueryRepository(MediaReferenceQueryRepositoryInterface):
    """In-memory media reference query repository."""

    def __init__(self) -> None:
        self.referenced_keys: set[MediaObjectKey] = set()
        self.calls: list[tuple[UserId | None, tuple[MediaObjectKey, ...] | None]] = []
        self.references_by_asset: dict[MediaAssetId, list[MediaReference]] = {}
        self.reference_calls: list[tuple[UserId, MediaAssetId]] = []

    async def find_media_references(
        self,
        user_id: UserId,
        media_asset_id: MediaAssetId,
    ) -> list[MediaReference]:
        """Return stubbed references for a media asset."""
        self.reference_calls.append((user_id, media_asset_id))
        return list(self.references_by_asset.get(media_asset_id, []))

    async def find_media_keys_for_session(self, user_id: UserId, session_id: SessionId) -> set[MediaObjectKey]:
        """Return stubbed session media keys."""
        del user_id, session_id
        return set()
