"""Tests for per-operation S3 client acquisition and release."""

from __future__ import annotations

import sys
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest

from filomesa.domain.value_objects.media_object_key import MediaObjectKey
from filomesa.infrastructure.storage.s3 import S3StorageService
from tests.unit.infrastructure.storage.test_s3_storage import _make_settings


@pytest.mark.asyncio
async def test_each_storage_operation_releases_its_s3_client() -> None:
    acquisitions: list[tuple[str, dict[str, Any]]] = []
    releases: list[str] = []
    client = MagicMock()
    client.delete_object = AsyncMock(side_effect=[None, RuntimeError("operation failed")])

    class Session:
        def client(self, service: str, **kwargs: Any) -> Any:
            @asynccontextmanager
            async def client_context() -> AsyncGenerator[MagicMock]:
                acquisitions.append((service, kwargs))
                try:
                    yield client
                finally:
                    releases.append(service)

            return client_context()

    aioboto3 = MagicMock()
    aioboto3.Session.side_effect = Session
    previous_module = sys.modules.get("aioboto3")
    sys.modules["aioboto3"] = aioboto3
    try:
        storage = S3StorageService(_make_settings())
        await storage.delete(MediaObjectKey("media/u/message/one.bin"))
        with pytest.raises(RuntimeError, match="operation failed"):
            await storage.delete(MediaObjectKey("media/u/message/two.bin"))
    finally:
        if previous_module is None:
            sys.modules.pop("aioboto3", None)
        else:
            sys.modules["aioboto3"] = previous_module

    assert acquisitions == [("s3", {}), ("s3", {})]
    assert releases == ["s3", "s3"]
