"""Media upload -> read -> reference -> storage failure through the real app, authorization, and database.

Only the byte store and the image decoder are replaced; routing, auth, CSRF, the use case, the unit of work, the
error handlers, and PostgreSQL are real. Persisted state is read back through separate requests.
"""

from __future__ import annotations

import asyncio
from collections.abc import Generator
from contextlib import contextmanager
from typing import BinaryIO
from unittest.mock import AsyncMock, patch

import httpx2
import pytest

from filomesa.domain.errors.codes import MediaErrorCode
from filomesa.domain.services.image_transformer import TransformedImageVariant
from filomesa.domain.services.media_storage import AudioProperties, BlobAttributes
from filomesa.domain.services.media_storage import ImageProperties as StorageImageProperties
from filomesa.domain.value_objects.durable_runtime_contract import RUNTIME_CONTRACT_VERSION_HEADER
from filomesa.domain.value_objects.media_asset import ImageProperties, MediaVariantKind
from filomesa.domain.value_objects.media_object_key import MediaObjectKey
from filomesa.presentation.schemas.responses.media import MediaListResponse, MediaResponseItem
from filomesa.presentation.server_factory import create_app_factory
from tests.factories import make_http_test_client
from tests.fakes.media_storage import FakeMediaStorage
from tests.integration.test_chat_session_http_flow import _RUNTIME_CONTRACT_VERSION, _login
from tests.integration.test_login_settings_composition import _create_login_user
from tests.integration.test_refresh_cookie_flow import _compose_settings_env, _csrf_header

_BASE_URL = "http://testserver"
_UPLOAD_PATH = "/api/media/uploads"
_ORIGINAL_BYTES = b"original-image-bytes"
_RESIZED_BYTES = b"resized-image-bytes"


class _TwoVariantTransformer:
    """Stands in for the image decoder: deterministic original + resized variants."""

    async def transform(self, raw_data: bytes) -> tuple[TransformedImageVariant, ...]:
        del raw_data
        return tuple(
            TransformedImageVariant(
                kind=kind,
                data=data,
                content_type="image/avif",
                extension="avif",
                properties=ImageProperties(width=4, height=3),
            )
            for kind, data in (
                (MediaVariantKind.ORIGINAL, _ORIGINAL_BYTES),
                (MediaVariantKind.RESIZED, _RESIZED_BYTES),
            )
        )

    def close(self) -> None:
        return None


class _SecondPutFailsStorage(FakeMediaStorage):
    """Accepts the first object, then fails like an unreachable object store."""

    async def put(
        self,
        key: MediaObjectKey,
        data: BinaryIO,
        content_type: str,
        *,
        attributes: BlobAttributes,
        image_properties: StorageImageProperties | None = None,
        audio_properties: AudioProperties | None = None,
    ) -> None:
        if self.objects:
            raise ConnectionError("object store unreachable")
        await super().put(
            key,
            data,
            content_type,
            attributes=attributes,
            image_properties=image_properties,
            audio_properties=audio_properties,
        )


class _Sessions:
    """One app and client holding several logged-in cookie jars; ``as_user`` switches the active identity."""

    def __init__(self, client: httpx2.Client, jars: list[httpx2.Cookies]) -> None:
        self.client = client
        self._jars = jars

    def as_user(self, index: int) -> httpx2.Client:
        self.client.cookies = httpx2.Cookies(self._jars[index])
        return self.client


@contextmanager
def _logged_in_users(
    isolated_database_url: str,
    isolated_runtime_database_url: str,
    monkeypatch: pytest.MonkeyPatch,
    storage: FakeMediaStorage,
    *,
    user_count: int = 1,
) -> Generator[_Sessions]:
    users = [asyncio.run(_create_login_user(isolated_database_url)) for _ in range(user_count)]
    _compose_settings_env(monkeypatch, runtime_url=isolated_runtime_database_url, cookie_secure=False)
    app = create_app_factory()
    with (
        patch("filomesa.infrastructure.storage.s3.S3StorageService.check_health", new=AsyncMock(return_value=True)),
        make_http_test_client(app, base_url=_BASE_URL, same_origin=True) as client,
    ):
        # Lifespan has built the real S3 adapter and decoder; swap only those two byte-level collaborators.
        app.state.storage_service = storage
        app.state.image_transformer = _TwoVariantTransformer()
        client.headers[RUNTIME_CONTRACT_VERSION_HEADER] = _RUNTIME_CONTRACT_VERSION
        jars: list[httpx2.Cookies] = []
        for credentials in users:
            client.cookies.clear()
            _login(client, credentials)
            jars.append(httpx2.Cookies(client.cookies))
        yield _Sessions(client, jars)


def _upload(client: httpx2.Client) -> httpx2.Response:
    return client.post(
        _UPLOAD_PATH,
        data={"purpose": "vision"},
        files={"file": ("photo.png", b"raw-upload", "image/png")},
        headers=_csrf_header(client),
    )


def _media_items(client: httpx2.Client) -> list[MediaResponseItem]:
    response = client.get("/api/media")
    assert response.status_code == 200, response.text
    return MediaListResponse.model_validate(response.json()).items


def test_upload_reference_and_cross_user_isolation(
    isolated_database_url: str,
    isolated_runtime_database_url: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """An upload is temporary and readable by its owner only; a message reference flips it to in-use."""
    storage = FakeMediaStorage()
    with _logged_in_users(
        isolated_database_url, isolated_runtime_database_url, monkeypatch, storage, user_count=2
    ) as users:
        owner = users.as_user(0)
        uploaded = _upload(owner)
        assert uploaded.status_code == 200, uploaded.text
        asset_id = uploaded.json()["media_asset_id"]
        assert len(storage.objects) == 2

        [item] = _media_items(owner)
        assert (str(item.media_asset_id), item.status, item.referenced_session_count) == (asset_id, "temporary", 0)
        assert sorted(v.kind for v in item.variants) == ["original", "resized"]

        content_path = f"/api/media/assets/{asset_id}/content"
        full = owner.get(content_path, params={"representation": "full"})
        assert (full.status_code, full.content) == (200, _ORIGINAL_BYTES)
        display = owner.get(content_path, params={"representation": "display"})
        assert (display.status_code, display.content) == (200, _RESIZED_BYTES)

        # Another user can neither read, list, nor learn the references of the asset.
        other = users.as_user(1)
        assert other.get(content_path, params={"representation": "full"}).status_code == 404
        assert other.get(f"/api/media/assets/{asset_id}/references").status_code == 404
        assert _media_items(other) == []

        owner = users.as_user(0)
        created = owner.post(
            "/api/sessions",
            json={
                "session_title": "with image",
                "messages": [
                    {
                        "role": "user",
                        "parts": [{"type": "image", "media_type": "image/avif", "media_asset_id": asset_id}],
                    }
                ],
            },
            headers=_csrf_header(owner),
        )
        assert created.status_code == 200, created.text
        session_id = created.json()["session"]["id"]

        [referenced] = _media_items(owner)
        assert (referenced.status, referenced.state, referenced.referenced_session_count) == (
            "in_use",
            "persistent",
            1,
        )
        assert referenced.expires_at is None
        references = owner.get(f"/api/media/assets/{asset_id}/references")
        assert references.status_code == 200, references.text
        assert [(r["session_id"], r["session_title"]) for r in references.json()["items"]] == [
            (session_id, "with image")
        ]


def test_storage_failure_mid_upload_leaves_no_asset_and_no_orphan_object(
    isolated_database_url: str,
    isolated_runtime_database_url: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A store failure after the first variant is rolled back: error contract, no DB row, no stored object."""
    storage = _SecondPutFailsStorage()
    with _logged_in_users(isolated_database_url, isolated_runtime_database_url, monkeypatch, storage) as users:
        client = users.as_user(0)
        failed = _upload(client)

        assert failed.status_code == 500, failed.text
        assert failed.json()["error_code"] == MediaErrorCode.STORAGE_ERROR
        assert _media_items(client) == []
        assert storage.objects == {}
