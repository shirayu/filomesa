"""Unit tests for S3 storage object transfer operations."""

from unittest.mock import AsyncMock, MagicMock

import pytest

from filomesa.domain.value_objects.media_object_key import MediaObjectKey, MediaObjectPrefix
from filomesa.infrastructure.storage.s3 import S3StorageService
from tests.unit.infrastructure.storage.test_s3_storage import (
    _make_mock_session,
    _make_paginator_client,
    _make_settings,
    _patch_aioboto3,
)


class TestS3StorageServiceMove:
    @pytest.mark.asyncio
    async def test_move_copies_then_deletes(self) -> None:
        client = MagicMock()
        client.copy_object = AsyncMock()
        client.delete_object = AsyncMock()
        mock_aioboto3 = _make_mock_session(client)

        svc = S3StorageService(_make_settings())
        with _patch_aioboto3(mock_aioboto3):
            await svc.move(MediaObjectKey("media/u/pending/x/f.bin"), MediaObjectKey("media/u/msg42/f.bin"))

        client.copy_object.assert_awaited_once_with(
            Bucket="test-bucket",
            CopySource={"Bucket": "test-bucket", "Key": "media/u/pending/x/f.bin"},
            Key="media/u/msg42/f.bin",
            MetadataDirective="COPY",
            TaggingDirective="REPLACE",
        )
        client.delete_object.assert_awaited_once_with(Bucket="test-bucket", Key="media/u/pending/x/f.bin")


class TestS3StorageServiceMovePrefix:
    @pytest.mark.asyncio
    async def test_move_prefix_copies_then_deletes_each(self) -> None:
        pages: list[dict[str, object]] = [
            {"Contents": [{"Key": "media/u/pending/x/f1.bin"}, {"Key": "media/u/pending/x/f2.bin"}]}
        ]
        client, mock_aioboto3 = _make_paginator_client(pages)
        client.copy_object = AsyncMock()
        client.delete_object = AsyncMock()

        svc = S3StorageService(_make_settings())
        with _patch_aioboto3(mock_aioboto3):
            await svc.move_prefix(MediaObjectPrefix("media/u/pending/x/"), MediaObjectPrefix("media/u/msg42/part1/"))

        assert client.copy_object.await_count == 2
        assert client.delete_object.await_count == 2
        client.copy_object.assert_any_await(
            Bucket="test-bucket",
            CopySource={"Bucket": "test-bucket", "Key": "media/u/pending/x/f1.bin"},
            Key="media/u/msg42/part1/f1.bin",
            MetadataDirective="COPY",
            TaggingDirective="REPLACE",
        )
        client.copy_object.assert_any_await(
            Bucket="test-bucket",
            CopySource={"Bucket": "test-bucket", "Key": "media/u/pending/x/f2.bin"},
            Key="media/u/msg42/part1/f2.bin",
            MetadataDirective="COPY",
            TaggingDirective="REPLACE",
        )
        client.delete_object.assert_any_await(Bucket="test-bucket", Key="media/u/pending/x/f1.bin")
        client.delete_object.assert_any_await(Bucket="test-bucket", Key="media/u/pending/x/f2.bin")

    @pytest.mark.asyncio
    async def test_move_prefix_empty_page_skipped(self) -> None:
        pages: list[dict[str, object]] = [{"Contents": []}, {"Contents": [{"Key": "media/u/pending/x/f3.bin"}]}]
        client, mock_aioboto3 = _make_paginator_client(pages)
        client.copy_object = AsyncMock()
        client.delete_object = AsyncMock()

        svc = S3StorageService(_make_settings())
        with _patch_aioboto3(mock_aioboto3):
            await svc.move_prefix(MediaObjectPrefix("media/u/pending/x/"), MediaObjectPrefix("media/u/msg42/part1/"))

        assert client.copy_object.await_count == 1
        assert client.delete_object.await_count == 1
        client.copy_object.assert_awaited_once_with(
            Bucket="test-bucket",
            CopySource={"Bucket": "test-bucket", "Key": "media/u/pending/x/f3.bin"},
            Key="media/u/msg42/part1/f3.bin",
            MetadataDirective="COPY",
            TaggingDirective="REPLACE",
        )


class TestS3StorageServiceCopyPrefix:
    @pytest.mark.asyncio
    async def test_copy_prefix_copies_each_without_deleting(self) -> None:
        pages: list[dict[str, object]] = [
            {"Contents": [{"Key": "media/u/pending/x/f1.bin"}, {"Key": "media/u/pending/x/f2.bin"}]}
        ]
        client, mock_aioboto3 = _make_paginator_client(pages)
        client.copy_object = AsyncMock()
        client.delete_object = AsyncMock()

        svc = S3StorageService(_make_settings())
        with _patch_aioboto3(mock_aioboto3):
            await svc.copy_prefix(MediaObjectPrefix("media/u/pending/x/"), MediaObjectPrefix("media/u/msg42/part1/"))

        assert client.copy_object.await_count == 2
        assert client.delete_object.await_count == 0
        client.copy_object.assert_any_await(
            Bucket="test-bucket",
            CopySource={"Bucket": "test-bucket", "Key": "media/u/pending/x/f1.bin"},
            Key="media/u/msg42/part1/f1.bin",
            MetadataDirective="COPY",
            TaggingDirective="REPLACE",
        )
        client.copy_object.assert_any_await(
            Bucket="test-bucket",
            CopySource={"Bucket": "test-bucket", "Key": "media/u/pending/x/f2.bin"},
            Key="media/u/msg42/part1/f2.bin",
            MetadataDirective="COPY",
            TaggingDirective="REPLACE",
        )

    @pytest.mark.asyncio
    async def test_copy_prefix_empty_page_skipped(self) -> None:
        pages: list[dict[str, object]] = [{"Contents": []}, {"Contents": [{"Key": "media/u/pending/x/f3.bin"}]}]
        client, mock_aioboto3 = _make_paginator_client(pages)
        client.copy_object = AsyncMock()

        svc = S3StorageService(_make_settings())
        with _patch_aioboto3(mock_aioboto3):
            await svc.copy_prefix(MediaObjectPrefix("media/u/pending/x/"), MediaObjectPrefix("media/u/msg42/part1/"))

        assert client.copy_object.await_count == 1
        client.copy_object.assert_awaited_once_with(
            Bucket="test-bucket",
            CopySource={"Bucket": "test-bucket", "Key": "media/u/pending/x/f3.bin"},
            Key="media/u/msg42/part1/f3.bin",
            MetadataDirective="COPY",
            TaggingDirective="REPLACE",
        )
