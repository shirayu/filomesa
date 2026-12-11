"""Unit tests for S3StorageService."""

from __future__ import annotations

import io
import sys
from collections.abc import AsyncGenerator, Generator
from contextlib import asynccontextmanager, contextmanager
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest
from pydantic import SecretStr

from filomesa.domain.services.media_storage import (
    BlobAttributes,
    ImageProperties,
)
from filomesa.domain.value_objects.media_object_key import MediaObjectKey, MediaObjectPrefix
from filomesa.infrastructure.config.models import StorageSettings
from filomesa.infrastructure.storage.s3 import S3StorageService


def _make_settings(
    *,
    bucket: str = "test-bucket",
    endpoint_url: str | None = None,
    access_key_id: SecretStr | None = None,
    secret_access_key: SecretStr | None = None,
    region: str = "auto",
    presigned_url_expires_seconds: int = 3600,
) -> StorageSettings:
    return StorageSettings(
        bucket=bucket,
        endpoint_url=endpoint_url,
        access_key_id=access_key_id,
        secret_access_key=secret_access_key,
        region=region,
        presigned_url_expires_seconds=presigned_url_expires_seconds,
    )


def _make_mock_session(client: MagicMock) -> MagicMock:
    """Build a mock aioboto3 Session whose .client() is an async context manager."""

    @asynccontextmanager
    async def _client_ctx(*_args: Any, **_kwargs: Any) -> AsyncGenerator[MagicMock]:
        yield client

    session = MagicMock()
    session.client = _client_ctx
    mock_aioboto3 = MagicMock()
    mock_aioboto3.Session.return_value = session
    return mock_aioboto3


class TestS3StorageServiceClientKwargs:
    def test_no_optional_fields(self) -> None:
        svc = S3StorageService(_make_settings())
        assert svc._client_kwargs() == {}

    def test_endpoint_url(self) -> None:
        svc = S3StorageService(_make_settings(endpoint_url="http://seaweedfs:8333"))
        assert svc._client_kwargs()["endpoint_url"] == "http://seaweedfs:8333"

    def test_access_key_id(self) -> None:
        svc = S3StorageService(_make_settings(access_key_id=SecretStr("AKID")))
        assert svc._client_kwargs()["aws_access_key_id"] == "AKID"

    def test_secret_access_key(self) -> None:
        svc = S3StorageService(_make_settings(secret_access_key=SecretStr("secret")))
        assert svc._client_kwargs()["aws_secret_access_key"] == "secret"

    def test_region_non_auto(self) -> None:
        svc = S3StorageService(_make_settings(region="us-east-1"))
        assert svc._client_kwargs()["region_name"] == "us-east-1"

    def test_region_auto_excluded(self) -> None:
        svc = S3StorageService(_make_settings(region="auto"))
        assert "region_name" not in svc._client_kwargs()

    def test_all_optional_fields(self) -> None:
        svc = S3StorageService(
            _make_settings(
                endpoint_url="http://r2.example.com",
                access_key_id=SecretStr("KEY"),
                secret_access_key=SecretStr("SEC"),
                region="us-west-2",
            )
        )
        kw = svc._client_kwargs()
        assert kw["endpoint_url"] == "http://r2.example.com"
        assert kw["aws_access_key_id"] == "KEY"
        assert kw["aws_secret_access_key"] == "SEC"
        assert kw["region_name"] == "us-west-2"


class TestS3StorageServicePut:
    @pytest.mark.asyncio
    async def test_put_calls_upload_fileobj(self) -> None:
        client = MagicMock()
        client.upload_fileobj = AsyncMock()
        mock_aioboto3 = _make_mock_session(client)

        svc = S3StorageService(_make_settings())
        data = io.BytesIO(b"bytes")

        with _patch_aioboto3(mock_aioboto3):
            await svc.put(MediaObjectKey("media/u/pending/x/img.jpg"), data, "image/jpeg", attributes=BlobAttributes())

        client.upload_fileobj.assert_awaited_once_with(
            data,
            "test-bucket",
            "media/u/pending/x/img.jpg",
            ExtraArgs={
                "ContentType": "image/jpeg",
                "Tagging": "filomesa-media-lifecycle=pending",
            },
        )

    @pytest.mark.asyncio
    async def test_put_maps_attributes_to_s3_metadata(self) -> None:
        client = MagicMock()
        client.upload_fileobj = AsyncMock()
        mock_aioboto3 = _make_mock_session(client)

        svc = S3StorageService(_make_settings())
        data = io.BytesIO(b"bytes")

        with _patch_aioboto3(mock_aioboto3):
            await svc.put(
                MediaObjectKey("media/u/pending/x/img.jpg"),
                data,
                "image/jpeg",
                attributes=BlobAttributes(original_filename="photo.jpg"),
                image_properties=ImageProperties(width=640, height=480),
            )

        client.upload_fileobj.assert_awaited_once_with(
            data,
            "test-bucket",
            "media/u/pending/x/img.jpg",
            ExtraArgs={
                "ContentType": "image/jpeg",
                "Metadata": {
                    "image-width": "640",
                    "image-height": "480",
                },
                "Tagging": "filomesa-media-lifecycle=pending",
            },
        )

    @pytest.mark.asyncio
    async def test_put_does_not_map_non_ascii_filename_to_s3_metadata(self) -> None:
        client = MagicMock()
        client.upload_fileobj = AsyncMock()
        mock_aioboto3 = _make_mock_session(client)

        svc = S3StorageService(_make_settings())
        data = io.BytesIO(b"bytes")

        with _patch_aioboto3(mock_aioboto3):
            await svc.put(
                MediaObjectKey("media/u/pending/x/img.jpg"),
                data,
                "image/jpeg",
                attributes=BlobAttributes(original_filename="\u304a\u306d\u304c\u3044.png"),
                image_properties=ImageProperties(width=255, height=213),
            )

        extra_args = client.upload_fileobj.await_args.kwargs["ExtraArgs"]
        metadata = extra_args["Metadata"]
        assert "original-filename" not in metadata
        assert metadata == {
            "image-width": "255",
            "image-height": "213",
        }
        assert all(item.encode("ascii") for pair in metadata.items() for item in pair)

    @pytest.mark.asyncio
    async def test_put_non_pending_key_omits_tagging(self) -> None:
        client = MagicMock()
        client.upload_fileobj = AsyncMock()
        mock_aioboto3 = _make_mock_session(client)

        svc = S3StorageService(_make_settings())
        data = io.BytesIO(b"bytes")

        with _patch_aioboto3(mock_aioboto3):
            await svc.put(MediaObjectKey("media/u/message/x/img.jpg"), data, "image/jpeg", attributes=BlobAttributes())

        _args, call_kwargs = client.upload_fileobj.call_args
        assert "Tagging" not in call_kwargs["ExtraArgs"]


class TestS3StorageServiceListObjects:
    @pytest.mark.asyncio
    async def test_list_objects_uses_pagination_and_head_metadata(self) -> None:
        from datetime import UTC, datetime

        client = MagicMock()
        client.list_objects_v2 = AsyncMock(
            return_value={
                "Contents": [
                    {
                        "Key": "media/u/a.jpg",
                        "Size": 123,
                        "LastModified": datetime(2026, 1, 2, 3, 4, 5, tzinfo=UTC),
                    }
                ],
                "NextContinuationToken": "next-token",
            }
        )
        client.head_object = AsyncMock(
            return_value={
                "ContentType": "image/jpeg",
                "Metadata": {
                    "original-filename": "a.jpg",
                    "image-width": "100",
                    "image-height": "200",
                },
            }
        )
        mock_aioboto3 = _make_mock_session(client)

        svc = S3StorageService(_make_settings())
        with _patch_aioboto3(mock_aioboto3):
            page = await svc.list_objects(MediaObjectPrefix("media/u/"), limit=10, cursor="cursor-token")

        client.list_objects_v2.assert_awaited_once_with(
            Bucket="test-bucket",
            Prefix="media/u/",
            MaxKeys=10,
            ContinuationToken="cursor-token",
        )
        client.head_object.assert_awaited_once_with(Bucket="test-bucket", Key="media/u/a.jpg")
        assert page.next_cursor == "next-token"
        assert len(page.items) == 1
        item = page.items[0]
        assert item.key == "media/u/a.jpg"
        assert item.size_bytes == 123
        assert item.content_type == "image/jpeg"
        assert item.attributes == BlobAttributes()
        assert item.image_properties == ImageProperties(width=100, height=200)


class TestS3StorageServiceGet:
    @pytest.mark.asyncio
    async def test_get_reads_body(self) -> None:
        body_cm = MagicMock()
        body_cm.__aenter__ = AsyncMock(return_value=body_cm)
        body_cm.__aexit__ = AsyncMock(return_value=False)
        body_cm.read = AsyncMock(return_value=b"content")

        client = MagicMock()
        client.get_object = AsyncMock(return_value={"Body": body_cm})
        mock_aioboto3 = _make_mock_session(client)

        svc = S3StorageService(_make_settings())
        with _patch_aioboto3(mock_aioboto3):
            result = await svc.get(MediaObjectKey("media/u/msg1/img.jpg"))

        assert result == b"content"
        client.get_object.assert_awaited_once_with(Bucket="test-bucket", Key="media/u/msg1/img.jpg")


class TestS3StorageServiceGetUrl:
    @pytest.mark.asyncio
    async def test_get_url_uses_settings_ttl(self) -> None:
        client = MagicMock()
        client.generate_presigned_url = AsyncMock(return_value="https://signed.example.com/x")
        mock_aioboto3 = _make_mock_session(client)

        svc = S3StorageService(_make_settings(presigned_url_expires_seconds=7200))
        with _patch_aioboto3(mock_aioboto3):
            url = await svc.get_url(MediaObjectKey("media/u/msg1/img.jpg"))

        assert url == "https://signed.example.com/x"
        client.generate_presigned_url.assert_awaited_once_with(
            "get_object",
            Params={"Bucket": "test-bucket", "Key": "media/u/msg1/img.jpg"},
            ExpiresIn=7200,
        )

    @pytest.mark.asyncio
    async def test_get_url_override_ttl(self) -> None:
        client = MagicMock()
        client.generate_presigned_url = AsyncMock(return_value="https://signed.example.com/y")
        mock_aioboto3 = _make_mock_session(client)

        svc = S3StorageService(_make_settings(presigned_url_expires_seconds=3600))
        with _patch_aioboto3(mock_aioboto3):
            await svc.get_url(MediaObjectKey("media/u/msg1/img.jpg"), expires_in=300)

        _args, call_kwargs = client.generate_presigned_url.call_args
        assert call_kwargs["ExpiresIn"] == 300


class TestS3StorageServiceDelete:
    @pytest.mark.asyncio
    async def test_delete_calls_delete_object(self) -> None:
        client = MagicMock()
        client.delete_object = AsyncMock()
        mock_aioboto3 = _make_mock_session(client)

        svc = S3StorageService(_make_settings())
        with _patch_aioboto3(mock_aioboto3):
            await svc.delete(MediaObjectKey("media/u/msg1/img.jpg"))

        client.delete_object.assert_awaited_once_with(Bucket="test-bucket", Key="media/u/msg1/img.jpg")


class TestS3StorageServiceCheckHealth:
    @pytest.mark.asyncio
    async def test_check_health_returns_true_when_head_bucket_succeeds(self) -> None:
        client = MagicMock()
        client.head_bucket = AsyncMock()
        mock_aioboto3 = _make_mock_session(client)

        svc = S3StorageService(_make_settings())
        with _patch_aioboto3(mock_aioboto3):
            result = await svc.check_health()

        assert result is True
        client.head_bucket.assert_awaited_once_with(Bucket="test-bucket")

    @pytest.mark.asyncio
    async def test_check_health_returns_false_without_logging_raw_exception(
        self, caplog: pytest.LogCaptureFixture
    ) -> None:
        client = MagicMock()
        client.head_bucket = AsyncMock(side_effect=Exception("connection refused"))
        mock_aioboto3 = _make_mock_session(client)

        svc = S3StorageService(_make_settings())
        with _patch_aioboto3(mock_aioboto3):
            result = await svc.check_health()

        assert result is False
        assert "connection refused" not in caplog.text
        assert "test-bucket" not in caplog.text


class TestS3StorageServiceDeletePrefix:
    @pytest.mark.asyncio
    async def test_delete_prefix_batches_objects(self) -> None:
        pages: list[dict[str, object]] = [{"Contents": [{"Key": "media/u/msg1/a.jpg"}, {"Key": "media/u/msg1/b.jpg"}]}]
        client, mock_aioboto3 = _make_paginator_client(pages)

        svc = S3StorageService(_make_settings())
        with _patch_aioboto3(mock_aioboto3):
            await svc.delete_prefix(MediaObjectPrefix("media/u/msg1/"))

        client.delete_objects.assert_awaited_once_with(
            Bucket="test-bucket",
            Delete={"Objects": [{"Key": "media/u/msg1/a.jpg"}, {"Key": "media/u/msg1/b.jpg"}]},
        )

    @pytest.mark.asyncio
    async def test_delete_prefix_empty_page_skipped(self) -> None:
        pages: list[dict[str, object]] = [{"Contents": []}, {"Contents": [{"Key": "media/u/msg2/c.jpg"}]}]
        client, mock_aioboto3 = _make_paginator_client(pages)

        svc = S3StorageService(_make_settings())
        with _patch_aioboto3(mock_aioboto3):
            await svc.delete_prefix(MediaObjectPrefix("media/u/msg2/"))

        assert client.delete_objects.await_count == 1
        call_args = client.delete_objects.call_args
        assert call_args.kwargs["Delete"]["Objects"] == [{"Key": "media/u/msg2/c.jpg"}]

    @pytest.mark.asyncio
    async def test_delete_prefix_no_contents_key(self) -> None:
        pages: list[dict[str, object]] = [{}]
        client, mock_aioboto3 = _make_paginator_client(pages)

        svc = S3StorageService(_make_settings())
        with _patch_aioboto3(mock_aioboto3):
            await svc.delete_prefix(MediaObjectPrefix("media/u/empty/"))

        client.delete_objects.assert_not_awaited()


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


@contextmanager
def _patch_aioboto3(mock_aioboto3: MagicMock) -> Generator[None]:
    """Inject mock_aioboto3 into sys.modules so inline `import aioboto3` picks it up."""
    original = sys.modules.get("aioboto3")
    sys.modules["aioboto3"] = mock_aioboto3  # pyright: ignore[reportArgumentType]  # MagicMock substitutes for module
    try:
        yield
    finally:
        if original is None:
            sys.modules.pop("aioboto3", None)
        else:
            sys.modules["aioboto3"] = original


def _make_paginator_client(pages: list[dict[str, object]]) -> tuple[MagicMock, MagicMock]:
    """Return (client, mock_aioboto3) with a paginator that yields `pages`."""

    async def _paginate(**_kw: Any) -> AsyncGenerator[dict[str, object]]:
        for page in pages:
            yield page

    paginator = MagicMock()
    paginator.paginate = _paginate

    client = MagicMock()
    client.get_paginator = MagicMock(return_value=paginator)
    client.delete_objects = AsyncMock()

    return client, _make_mock_session(client)
