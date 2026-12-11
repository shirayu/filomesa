"""Stable authenticated media content URL construction."""

from filomesa.domain.value_objects.identifiers import MediaAssetId
from filomesa.domain.value_objects.media_asset import MediaRepresentation


def media_content_url(media_asset_id: MediaAssetId, representation: MediaRepresentation) -> str:
    return f"/api/media/assets/{media_asset_id}/content?representation={representation.value}"
