"""Tests for storage helper branches not exercised via UploadMediaUseCase."""

from __future__ import annotations

import logging
from unittest.mock import AsyncMock

import pytest

from filomesa.domain.services.media_storage import MediaStorageInterface
from filomesa.domain.services.storage_error_code import extract_storage_error_code
from filomesa.domain.value_objects.identifiers import generate_media_asset_id, generate_user_id
from filomesa.domain.value_objects.media_object_key import MediaObjectKey
from filomesa.usecase.media.upload_media_storage import delete_after_failed_db_create


@pytest.fixture
def mock_storage() -> AsyncMock:
    return AsyncMock(spec=MediaStorageInterface)


class TestStorageErrorCode:
    def test_returns_none_when_response_attribute_missing(self) -> None:
        assert extract_storage_error_code(RuntimeError("boom")) is None

    def test_returns_none_when_response_is_not_a_dict(self) -> None:
        exc = RuntimeError("boom")
        vars(exc)["response"] = "not-a-dict"

        assert extract_storage_error_code(exc) is None

    def test_returns_none_when_error_key_is_not_a_dict(self) -> None:
        exc = RuntimeError("boom")
        vars(exc)["response"] = {"Error": "not-a-dict"}

        assert extract_storage_error_code(exc) is None

    def test_returns_none_when_code_is_not_a_string(self) -> None:
        exc = RuntimeError("boom")
        vars(exc)["response"] = {"Error": {"Code": 123}}

        assert extract_storage_error_code(exc) is None

    def test_returns_code_when_present(self) -> None:
        exc = RuntimeError("boom")
        vars(exc)["response"] = {"Error": {"Code": "NoSuchKey"}}

        assert extract_storage_error_code(exc) == "NoSuchKey"


class TestDeleteAfterFailedDbCreate:
    @pytest.mark.asyncio
    async def test_logs_warning_when_rollback_delete_fails(
        self, mock_storage: AsyncMock, caplog: pytest.LogCaptureFixture
    ) -> None:
        mock_storage.delete = AsyncMock(spec=MediaStorageInterface.delete, side_effect=OSError("delete failed"))
        user_id = generate_user_id()
        media_asset_id = generate_media_asset_id()
        cause = ValueError("db create failed")

        with caplog.at_level(logging.WARNING, logger="filomesa.usecase.media.upload_media_storage"):
            await delete_after_failed_db_create(
                storage=mock_storage,
                key=MediaObjectKey.parse("media/user/asset/original.avif"),
                user_id=user_id,
                media_asset_id=media_asset_id,
                phase="db_create",
                cause=cause,
            )

        records = [
            record
            for record in caplog.records
            if record.message == "Failed to roll back uploaded media object after database create failure"
        ]
        assert len(records) == 1
        assert records[0].__dict__["event"] == "media_upload_rollback_cleanup_failed"
        assert records[0].__dict__["media_asset_id"] == str(media_asset_id)
        assert records[0].__dict__["user_id"] == str(user_id)
        assert records[0].__dict__["phase"] == "db_create"
        assert records[0].__dict__["cause_type"] == "ValueError"

    @pytest.mark.asyncio
    async def test_does_not_log_when_rollback_delete_succeeds(
        self, mock_storage: AsyncMock, caplog: pytest.LogCaptureFixture
    ) -> None:
        with caplog.at_level(logging.WARNING, logger="filomesa.usecase.media.upload_media_storage"):
            await delete_after_failed_db_create(
                storage=mock_storage,
                key=MediaObjectKey.parse("media/user/asset/original.avif"),
                user_id=generate_user_id(),
                media_asset_id=generate_media_asset_id(),
                phase="db_create",
                cause=ValueError("db create failed"),
            )

        mock_storage.delete.assert_awaited_once()
        assert not caplog.records
