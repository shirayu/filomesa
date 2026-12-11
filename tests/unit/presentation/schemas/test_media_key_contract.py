"""Public media schemas must expose logical asset IDs, never storage keys."""

from filomesa.presentation.schemas.requests.media import MediaDeleteRequest, MediaPendingDeleteRequest
from filomesa.presentation.schemas.responses.media import MediaResponseItem


def test_public_media_contract_uses_asset_ids() -> None:
    assert "media_asset_ids" in MediaDeleteRequest.model_fields
    assert "media_asset_ids" in MediaPendingDeleteRequest.model_fields
    assert "media_asset_id" in MediaResponseItem.model_fields
    assert "key" not in MediaResponseItem.model_fields
