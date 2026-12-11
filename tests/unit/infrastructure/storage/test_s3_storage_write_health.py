"""Tests for the S3 object write/delete capability probe."""

from __future__ import annotations

import sys
from collections.abc import AsyncGenerator, Generator
from contextlib import asynccontextmanager, contextmanager
from typing import Any
from unittest.mock import AsyncMock, MagicMock
from uuid import UUID

import pytest
from pydantic import SecretStr

from filomesa.domain.services.media_storage import StorageWriteHealthStatus
from filomesa.infrastructure.config.models import StorageSettings
from filomesa.infrastructure.storage.s3 import S3StorageService


def _s3_method(**_kwargs: object) -> None:
    return None


def _make_settings() -> StorageSettings:
    return StorageSettings(
        bucket="test-bucket",
        endpoint_url=None,
        access_key_id=SecretStr("access"),
        secret_access_key=SecretStr("secret"),
        region="auto",
        presigned_url_expires_seconds=3600,
    )


def _mock_session(client: MagicMock) -> MagicMock:
    @asynccontextmanager
    async def client_context(*_args: Any, **_kwargs: Any) -> AsyncGenerator[MagicMock]:
        yield client

    session = MagicMock()
    session.client = client_context
    aioboto3 = MagicMock()
    aioboto3.Session.return_value = session
    return aioboto3


@contextmanager
def _patch_aioboto3(aioboto3: MagicMock) -> Generator[None]:
    original = sys.modules.get("aioboto3")
    sys.modules["aioboto3"] = aioboto3  # pyright: ignore[reportArgumentType]  # MagicMock substitutes for module
    try:
        yield
    finally:
        if original is None:
            sys.modules.pop("aioboto3", None)
        else:
            sys.modules["aioboto3"] = original


class TestS3WriteHealth:
    @pytest.mark.asyncio
    async def test_write_health_puts_and_deletes_reserved_probe_without_metadata(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        client = MagicMock()
        client.put_object = AsyncMock(spec=_s3_method)
        client.delete_object = AsyncMock(spec=_s3_method)
        mock_aioboto3 = _mock_session(client)
        probe_id = UUID("00000000-0000-4000-8000-000000000001")
        monkeypatch.setattr("filomesa.infrastructure.storage._s3_write_health.uuid4", lambda: probe_id)

        with _patch_aioboto3(mock_aioboto3):
            result = await S3StorageService(_make_settings()).check_write_health()

        assert result.status is StorageWriteHealthStatus.OK
        assert result.probe_key is None
        client.put_object.assert_awaited_once_with(
            Bucket="test-bucket",
            Key="media/_health/write-probe/00000000-0000-4000-8000-000000000001.txt",
            Body=b"filomesa storage write-health probe\n",
            ContentType="text/plain",
        )
        client.delete_object.assert_awaited_once_with(
            Bucket="test-bucket",
            Key="media/_health/write-probe/00000000-0000-4000-8000-000000000001.txt",
        )

    @pytest.mark.asyncio
    async def test_write_failure_does_not_delete_and_sanitizes_error(
        self, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
    ) -> None:
        client = MagicMock()
        client.put_object = AsyncMock(spec=_s3_method, side_effect=RuntimeError("Authorization: SECRET_SENTINEL"))
        client.delete_object = AsyncMock(spec=_s3_method)
        mock_aioboto3 = _mock_session(client)
        monkeypatch.setattr(
            "filomesa.infrastructure.storage._s3_write_health.uuid4",
            lambda: UUID("00000000-0000-4000-8000-000000000002"),
        )

        with _patch_aioboto3(mock_aioboto3):
            result = await S3StorageService(_make_settings()).check_write_health()

        assert result.status is StorageWriteHealthStatus.WRITE_FAILED
        assert result.probe_key is not None
        assert result.cause_type == "RuntimeError"
        client.delete_object.assert_not_awaited()
        assert "SECRET_SENTINEL" not in caplog.text

    @pytest.mark.asyncio
    async def test_timed_out_put_reports_possible_residual_probe(self, monkeypatch: pytest.MonkeyPatch) -> None:
        client = MagicMock()
        client.put_object = AsyncMock(spec=_s3_method, side_effect=TimeoutError())
        client.delete_object = AsyncMock(spec=_s3_method)
        mock_aioboto3 = _mock_session(client)
        monkeypatch.setattr(
            "filomesa.infrastructure.storage._s3_write_health.uuid4",
            lambda: UUID("00000000-0000-4000-8000-000000000003"),
        )

        with _patch_aioboto3(mock_aioboto3):
            result = await S3StorageService(_make_settings()).check_write_health()

        assert result.status is StorageWriteHealthStatus.WRITE_FAILED
        assert result.probe_key is not None
        client.delete_object.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_delete_failure_reports_key_and_safe_provider_code(
        self, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
    ) -> None:
        client = MagicMock()
        client.put_object = AsyncMock(spec=_s3_method)
        provider_error = RuntimeError("Authorization: SECRET_SENTINEL")
        provider_error.response = {"Error": {"Code": "AccessDenied"}}  # pyright: ignore[reportAttributeAccessIssue]  # Test-shaped provider response.
        client.delete_object = AsyncMock(spec=_s3_method, side_effect=provider_error)
        mock_aioboto3 = _mock_session(client)
        monkeypatch.setattr(
            "filomesa.infrastructure.storage._s3_write_health.uuid4",
            lambda: UUID("00000000-0000-4000-8000-000000000004"),
        )

        with _patch_aioboto3(mock_aioboto3):
            result = await S3StorageService(_make_settings()).check_write_health()

        assert result.status is StorageWriteHealthStatus.DELETE_FAILED
        assert result.probe_key is not None
        assert result.provider_error_code == "AccessDenied"
        assert "SECRET_SENTINEL" not in caplog.text

    @pytest.mark.asyncio
    async def test_probe_key_construction_failure_is_internal_error_without_key(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        def fail(_probe_id: object) -> None:
            raise ValueError("SECRET_SENTINEL")

        monkeypatch.setattr("filomesa.infrastructure.storage._s3_write_health.MediaKeyBuilder.write_health_probe", fail)

        result = await S3StorageService(_make_settings()).check_write_health()

        assert result.status is StorageWriteHealthStatus.INTERNAL_ERROR
        assert result.probe_key is None
        assert result.cause_type == "ValueError"

    @pytest.mark.asyncio
    async def test_client_session_failure_is_reported_as_write_failed(self) -> None:
        aioboto3 = MagicMock()
        aioboto3.Session.side_effect = RuntimeError("SECRET_SENTINEL")

        with _patch_aioboto3(aioboto3):
            result = await S3StorageService(_make_settings()).check_write_health()

        assert result.status is StorageWriteHealthStatus.WRITE_FAILED
        assert result.probe_key is not None
        assert result.cause_type == "RuntimeError"
