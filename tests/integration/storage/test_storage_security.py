"""Integration tests for storage security, verifying public access block."""

import asyncio
import io
import os
import urllib.error
import urllib.request
from collections.abc import Awaitable
from uuid import UUID

import pytest
import pytest_asyncio
from pydantic import SecretStr

from filomesa.domain.services.media_storage import BlobAttributes
from filomesa.domain.value_objects.media_constraints import MediaKeyBuilder, UploadPurpose
from filomesa.infrastructure.config.models import StorageSettings
from filomesa.infrastructure.storage.s3 import S3StorageService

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
class TestStorageSecurityIntegration:
    @pytest.mark.asyncio
    async def test_direct_non_signed_http_access_is_forbidden(self, s3_storage: S3StorageService) -> None:
        """Verify that direct HTTP access to the S3 bucket without signature is rejected."""
        user_id = UUID("123e4567-e89b-12d3-a456-426614174002")
        key = MediaKeyBuilder.pending(user_id, UploadPurpose.VISION, "upload_id", "original", "jpg")
        data_content = b"sensitive image binary content"

        # 1. Upload an object
        await _await_with_timeout(
            s3_storage.put(key, io.BytesIO(data_content), "image/jpeg", attributes=BlobAttributes()), "put"
        )

        try:
            # 2. Construct the direct HTTP URL
            # Standard S3/SeaweedFS URL pattern: {endpoint}/{bucket}/{key}
            direct_url = f"{s3_storage._settings.endpoint_url}/{s3_storage._bucket}/{key.to_wire_value()}"

            # 3. Send GET request without authorization/signature
            def make_request() -> int:
                try:
                    req = urllib.request.Request(direct_url, method="GET")
                    with urllib.request.urlopen(req, timeout=SEAWEEDFS_OPERATION_TIMEOUT_SECONDS) as response:
                        return int(response.status)
                except urllib.error.HTTPError as e:
                    return int(e.code)
                except Exception:
                    return -1

            status_code = await asyncio.to_thread(make_request)

            # Public access must be blocked, hence 403 Forbidden or 404 Not Found
            assert status_code in (403, 404), f"Expected 403 or 404, but got {status_code} for {direct_url}"

            # 4. Request a presigned URL and verify that access is allowed
            presigned_url = await _await_with_timeout(s3_storage.get_url(key), "presigned URL generation")

            def make_presigned_request() -> tuple[int, bytes]:
                try:
                    req = urllib.request.Request(presigned_url, method="GET")
                    with urllib.request.urlopen(req, timeout=SEAWEEDFS_OPERATION_TIMEOUT_SECONDS) as response:
                        return int(response.status), bytes(response.read())
                except urllib.error.HTTPError as e:
                    return int(e.code), b""
                except Exception:
                    return -1, b""

            presigned_status, presigned_body = await asyncio.to_thread(make_presigned_request)
            assert presigned_status == 200, f"Expected 200 for presigned URL, got {presigned_status}"
            assert presigned_body == data_content

        finally:
            # Clean up
            await _await_with_timeout(s3_storage.delete(key), "delete")
