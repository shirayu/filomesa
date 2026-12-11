"""S3 write/delete capability probe implementation."""

from __future__ import annotations

import logging
from typing import Any
from uuid import uuid4

from filomesa.domain.services.media_storage import StorageWriteHealthResult, StorageWriteHealthStatus
from filomesa.domain.services.storage_error_code import extract_storage_error_code
from filomesa.domain.value_objects.media_constraints import MediaKeyBuilder
from filomesa.domain.value_objects.media_object_key import MediaObjectKey

logger = logging.getLogger(__name__)


async def check_s3_write_health(bucket: str, client_kwargs: dict[str, Any]) -> StorageWriteHealthResult:
    """Write and delete a reserved probe object without exposing provider details."""
    try:
        probe_key = MediaKeyBuilder.write_health_probe(uuid4())
    except Exception as error:
        return _failure(
            StorageWriteHealthStatus.INTERNAL_ERROR,
            error,
            probe_key=None,
            message="Storage write-health probe failed internally",
        )

    wire_key = probe_key.to_wire_value()
    try:
        import aioboto3  # pyright: ignore[reportMissingModuleSource]  # aioboto3 ships no type stubs

        session = aioboto3.Session()
        async with session.client("s3", **client_kwargs) as s3:  # pyright: ignore[reportUnknownMemberType, reportGeneralTypeIssues, reportUnknownVariableType]  # aioboto3 ships no type stubs
            try:
                await s3.put_object(  # pyright: ignore[reportUnknownMemberType]  # aioboto3 ships no type stubs
                    Bucket=bucket,
                    Key=wire_key,
                    Body=b"filomesa storage write-health probe\n",
                    ContentType="text/plain",
                )
            except Exception as error:
                return _failure(
                    StorageWriteHealthStatus.WRITE_FAILED,
                    error,
                    probe_key=probe_key,
                    message="Storage write-health probe write failed",
                )

            try:
                await s3.delete_object(Bucket=bucket, Key=wire_key)  # pyright: ignore[reportUnknownMemberType]  # aioboto3 ships no type stubs
            except Exception as error:
                return _failure(
                    StorageWriteHealthStatus.DELETE_FAILED,
                    error,
                    probe_key=probe_key,
                    message="Storage write-health probe delete failed",
                )
    except Exception as error:
        return _failure(
            StorageWriteHealthStatus.WRITE_FAILED,
            error,
            probe_key=probe_key,
            message="Storage write-health probe write failed",
        )

    return StorageWriteHealthResult(status=StorageWriteHealthStatus.OK)


def _failure(
    status: StorageWriteHealthStatus,
    error: Exception,
    *,
    probe_key: MediaObjectKey | None,
    message: str,
) -> StorageWriteHealthResult:
    result = StorageWriteHealthResult.from_failure(
        status,
        probe_key=probe_key,
        provider_error_code=extract_storage_error_code(error),
        cause_type=type(error).__name__,
    )
    extra: dict[str, str | None] = {
        "event": "storage_write_health_failed",
        "status": result.status.value,
        "provider_error_code": result.provider_error_code,
        "cause_type": result.cause_type,
    }
    if result.probe_key is not None:
        extra["probe_key"] = result.probe_key.to_wire_value()
    logger.warning(message, extra=extra)
    return result


__all__ = ["check_s3_write_health"]
