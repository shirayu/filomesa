"""Unit tests for media dependency providers."""

from types import SimpleNamespace
from typing import Any
from unittest.mock import MagicMock

import pytest

from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface
from filomesa.domain.services.image_transformer import ImageTransformerInterface
from filomesa.domain.services.media_storage import MediaStorageInterface
from filomesa.presentation.dependencies.media_dependencies import (
    get_cleanup_user_media_usecase,
    get_delete_pending_media_usecase,
    get_delete_user_media_usecase,
    get_image_transformer,
    get_list_user_media_usecase,
    get_media_content_usecase,
    get_media_references_usecase,
    get_storage_service,
    get_upload_media_usecase,
)
from filomesa.usecase.media.delete_media_asset import DeleteMediaAssetUseCase
from filomesa.usecase.media.delete_pending_media import DeletePendingMediaUseCase
from filomesa.usecase.media.get_media_content import GetMediaContentUseCase
from filomesa.usecase.media.get_media_references import GetMediaReferencesUseCase
from filomesa.usecase.media.inventory import CleanupUserMediaUseCase, ListUserMediaUseCase
from filomesa.usecase.media.upload_media import UploadMediaUseCase
from tests.unit.conftest import make_request as _make_request


def test_get_storage_service_reads_app_state() -> None:
    storage = MagicMock(spec=MediaStorageInterface)
    request = _make_request(SimpleNamespace(storage_service=storage))
    assert get_storage_service(request) is storage


def test_get_image_transformer_reads_app_state() -> None:
    transformer = MagicMock(spec=ImageTransformerInterface)
    request = _make_request(SimpleNamespace(image_transformer=transformer))
    assert get_image_transformer(request) is transformer


@pytest.mark.parametrize(
    ("getter", "needs_storage", "needs_transformer", "usecase_type"),
    [
        (get_upload_media_usecase, True, True, UploadMediaUseCase),
        (get_media_content_usecase, True, False, GetMediaContentUseCase),
        (get_media_references_usecase, False, False, GetMediaReferencesUseCase),
        (get_list_user_media_usecase, False, False, ListUserMediaUseCase),
        (get_delete_user_media_usecase, True, False, DeleteMediaAssetUseCase),
        (get_delete_pending_media_usecase, True, False, DeletePendingMediaUseCase),
        (get_cleanup_user_media_usecase, True, False, CleanupUserMediaUseCase),
    ],
)
def test_media_usecase_dependencies_construct_expected_type(
    getter: Any, needs_storage: bool, needs_transformer: bool, usecase_type: type
) -> None:
    """Each media usecase getter is a 1-line constructor delegation; only the wired type varies."""
    uow = MagicMock(spec=UnitOfWorkInterface)
    kwargs: dict[str, Any] = {"uow": uow}
    if getter is get_upload_media_usecase:
        kwargs["request"] = _make_request(SimpleNamespace(audio_sanitizer=MagicMock()))
    if needs_storage:
        kwargs["storage"] = MagicMock(spec=MediaStorageInterface)
    if needs_transformer:
        kwargs["image_transformer"] = MagicMock(spec=ImageTransformerInterface)

    assert isinstance(getter(**kwargs), usecase_type)
