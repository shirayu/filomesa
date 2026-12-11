"""Integration tests for SeaweedFS S3 storage move operations."""

import asyncio
import io
import os
from collections.abc import Awaitable
from uuid import UUID

import pytest
import pytest_asyncio
from pydantic import SecretStr

from filomesa.domain.services.media_storage import BlobAttributes
from filomesa.domain.value_objects.media_constraints import MediaKeyBuilder, UploadPurpose
from filomesa.domain.value_objects.media_object_key import MediaObjectKey
from filomesa.infrastructure.config.models import StorageSettings
from filomesa.infrastructure.storage.s3 import S3StorageService
from tests.factories import validate_s3_head_object

# SeaweedFS settings. In local docker development, host port 29000 maps to 8333 (S3).
SEAWEEDFS_ENDPOINT = os.environ.get("FILOMESA_STORAGE_TEST_ENDPOINT_URL", "http://localhost:29000")
SEAWEEDFS_BUCKET = os.environ.get("FILOMESA_STORAGE_TEST_BUCKET", "test-bucket")
SEAWEEDFS_ACCESS_KEY = os.environ.get("FILOMESA_STORAGE_TEST_ACCESS_KEY_ID", "filomesa")
SEAWEEDFS_SECRET_KEY = os.environ.get("FILOMESA_STORAGE_TEST_SECRET_ACCESS_KEY", "filomesa_secret")
SEAWEEDFS_OPERATION_TIMEOUT_SECONDS = 3


async def _await_with_timeout[T](awaitable: Awaitable[T], operation: str) -> T:
    try:
        return await asyncio.wait_for(awaitable, timeout=SEAWEEDFS_OPERATION_TIMEOUT_SECONDS)
    except TimeoutError as error:
        raise AssertionError(f"SeaweedFS S3 {operation} timed out at {SEAWEEDFS_ENDPOINT}") from error


@pytest_asyncio.fixture
async def s3_storage() -> S3StorageService:
    settings = StorageSettings(
        bucket=SEAWEEDFS_BUCKET,
        endpoint_url=SEAWEEDFS_ENDPOINT,
        access_key_id=SecretStr(SEAWEEDFS_ACCESS_KEY),
        secret_access_key=SecretStr(SEAWEEDFS_SECRET_KEY),
        region="us-east-1",
        presigned_url_expires_seconds=3600,
    )
    svc = S3StorageService(settings)

    # Check if SeaweedFS is reachable
    if not await _await_with_timeout(svc.check_health(), "health check"):
        # Try to auto-create test bucket if missing
        import aioboto3  # pyright: ignore[reportMissingModuleSource]  # aioboto3 lacks upstream stubs

        session = aioboto3.Session()
        async with session.client("s3", **svc._client_kwargs()) as s3:  # pyright: ignore[reportUnknownMemberType, reportGeneralTypeIssues, reportUnknownVariableType]  # aioboto3 lacks stubs
            await _await_with_timeout(
                s3.create_bucket(Bucket=SEAWEEDFS_BUCKET),  # pyright: ignore[reportUnknownMemberType, reportUnknownArgumentType]  # aioboto3 lacks stubs
                "bucket creation",
            )
        # Re-check health
        assert await _await_with_timeout(svc.check_health(), "health re-check"), (
            f"SeaweedFS S3 is not available at {SEAWEEDFS_ENDPOINT}"
        )

    return svc


@pytest.mark.integration
class TestSeaweedFSMoveIntegration:
    @pytest.mark.asyncio
    async def test_move_prefix_preserves_content_type_in_seaweedfs(self, s3_storage: S3StorageService) -> None:
        user_id = UUID("123e4567-e89b-12d3-a456-426614174001")
        message_id = UUID("55555555-5555-4555-8555-555555555556")
        part_id = UUID("99999999-9999-4999-8999-999999999993")
        src_key = MediaKeyBuilder.pending(user_id, UploadPurpose.VISION, "upload_id", "original", "jpg")

        # move_prefix preserves filenames: dst key has the same suffix as src key
        src_prefix = MediaKeyBuilder.pending_prefix(user_id, UploadPurpose.VISION, "upload_id")
        dst_prefix = MediaKeyBuilder.message_prefix(user_id, message_id, part_id)
        src_wire = src_prefix.to_wire_value()
        dst_wire = dst_prefix.to_wire_value()
        dst_wire_key = dst_wire + src_key.to_wire_value()[len(src_wire) :]

        # 1. Put object with explicit ContentType
        data = io.BytesIO(b"seaweedfs test data")
        await _await_with_timeout(s3_storage.put(src_key, data, "image/jpeg", attributes=BlobAttributes()), "put")

        # 2. Move prefix
        await _await_with_timeout(s3_storage.move_prefix(src_prefix, dst_prefix), "move_prefix")

        # 3. Retrieve dst metadata via aioboto3 directly to check ContentType
        import aioboto3  # pyright: ignore[reportMissingModuleSource]  # aioboto3 lacks upstream stubs

        session = aioboto3.Session()
        async with session.client("s3", **s3_storage._client_kwargs()) as s3:  # pyright: ignore[reportUnknownMemberType, reportGeneralTypeIssues, reportUnknownVariableType]  # aioboto3 lacks stubs
            resp = validate_s3_head_object(
                await _await_with_timeout(
                    s3.head_object(Bucket=s3_storage._bucket, Key=dst_wire_key),  # pyright: ignore[reportUnknownMemberType, reportUnknownArgumentType]  # aioboto3 lacks stubs
                    "head_object",
                )
            )
            assert resp.content_type == "image/jpeg"

            # Cleanup
            await _await_with_timeout(s3_storage.delete(MediaObjectKey(dst_wire_key)), "delete")
