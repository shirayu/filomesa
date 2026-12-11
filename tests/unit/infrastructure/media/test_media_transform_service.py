"""Standalone transform service protocol and admission behavior."""

from collections.abc import AsyncIterator
from unittest.mock import AsyncMock

import httpx2
import pytest
from starlette.types import Message, Receive, Scope, Send

from filomesa.domain.errors.codes import MediaErrorCode, ServerErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.services.image_transformer import TransformedImageVariant
from filomesa.domain.services.media_storage import AudioProperties
from filomesa.domain.value_objects.media_asset import ImageProperties, MediaVariantKind
from filomesa.infrastructure.media_transform import app as media_transform_module
from filomesa.infrastructure.media_transform.app import (
    MediaTransformAdmissionMiddleware,
    create_media_transform_app,
)


@pytest.mark.asyncio
async def test_standalone_app_returns_binary_image_variants_and_keeps_app_lifecycle_out() -> None:
    app = create_media_transform_app()
    transformer = AsyncMock()
    transformer.transform_with_quality.return_value = (
        TransformedImageVariant(
            kind=MediaVariantKind.ORIGINAL,
            data=b"avif-image",
            content_type="image/avif",
            extension="avif",
            properties=ImageProperties(width=3, height=2),
        ),
    )
    app.state.image_transformer = transformer
    client = httpx2.AsyncClient(transport=httpx2.ASGITransport(app=app), base_url="http://media-transform")
    try:
        response = await client.post(
            "/v1/image/transform",
            content=b"raw-image",
            headers={
                "content-type": "application/octet-stream",
                "x-media-transform-quality": '{"small_image_quality_threshold_bytes":100,"small_image_quality":80}',
            },
        )
        assert response.status_code == 200
        assert response.content == b"avif-image"
        assert response.headers["x-media-transform-result"]
        transformer.transform_with_quality.assert_awaited_once()
    finally:
        await client.aclose()


@pytest.mark.asyncio
async def test_standalone_app_returns_audio_bytes_and_typed_properties() -> None:
    app = create_media_transform_app()
    sanitizer = AsyncMock()
    sanitizer.sanitize.return_value = (b"clean-audio", "audio/wav", "wav", AudioProperties(duration_seconds=1.25))
    app.state.audio_sanitizer = sanitizer
    client = httpx2.AsyncClient(transport=httpx2.ASGITransport(app=app), base_url="http://media-transform")
    try:
        response = await client.post(
            "/v1/audio/sanitize",
            content=b"raw-audio",
            headers={"content-type": "audio/wav"},
        )
        assert response.status_code == 200
        assert response.content == b"clean-audio"
        metadata = response.headers["x-media-transform-result"]
        assert '"duration_seconds":1.25' in metadata
        sanitizer.sanitize.assert_awaited_once_with("audio/wav", b"raw-audio")
    finally:
        await client.aclose()


@pytest.mark.asyncio
async def test_saturated_service_rejects_without_reading_request_body() -> None:
    body_read = False
    sent: list[int] = []

    async def inner(_scope: Scope, _receive: Receive, _send: Send) -> None:
        raise AssertionError("saturated request reached the application")

    middleware = MediaTransformAdmissionMiddleware(inner)
    await middleware._slots.acquire()
    await middleware._slots.acquire()

    async def receive() -> Message:
        nonlocal body_read
        body_read = True
        return {"type": "http.request", "body": b"unused"}

    async def send(message: Message) -> None:
        if message["type"] == "http.response.start":
            sent.append(message["status"])

    scope: Scope = {
        "type": "http",
        "asgi": {"version": "3.0", "spec_version": "2.3"},
        "http_version": "1.1",
        "path": "/v1/audio/sanitize",
        "method": "POST",
        "scheme": "http",
        "raw_path": b"/v1/audio/sanitize",
        "query_string": b"",
        "root_path": "",
        "headers": [],
        "client": ("testclient", 1234),
        "server": ("testserver", 80),
    }
    await middleware(scope, receive, send)
    assert not body_read
    assert sent == [503]


@pytest.mark.asyncio
async def test_declared_oversized_request_is_rejected_before_body_read() -> None:
    body_read = False
    statuses: list[int] = []

    async def inner(_scope: Scope, _receive: Receive, _send: Send) -> None:
        raise AssertionError("oversized request reached the application")

    middleware = MediaTransformAdmissionMiddleware(inner)

    async def receive() -> Message:
        nonlocal body_read
        body_read = True
        return {"type": "http.request", "body": b"unused"}

    async def send(message: Message) -> None:
        if message["type"] == "http.response.start":
            statuses.append(message["status"])

    scope: Scope = {
        "type": "http",
        "asgi": {"version": "3.0", "spec_version": "2.3"},
        "http_version": "1.1",
        "method": "POST",
        "scheme": "http",
        "path": "/v1/audio/sanitize",
        "raw_path": b"/v1/audio/sanitize",
        "query_string": b"",
        "root_path": "",
        "headers": [(b"content-length", b"26214401")],
        "client": ("testclient", 1234),
        "server": ("testserver", 80),
    }
    await middleware(scope, receive, send)
    assert not body_read
    assert statuses == [413]


@pytest.mark.asyncio
async def test_health_and_invalid_image_requests_return_contract_errors() -> None:
    app = create_media_transform_app()
    client = httpx2.AsyncClient(transport=httpx2.ASGITransport(app=app), base_url="http://media-transform")
    try:
        health = await client.get("/health")
        wrong_type = await client.post(
            "/v1/image/transform",
            content=b"image",
            headers={"content-type": "image/png"},
        )
        invalid_quality = await client.post(
            "/v1/image/transform",
            content=b"image",
            headers={
                "content-type": "application/octet-stream",
                "x-media-transform-quality": "not-json",
            },
        )

        assert health.json() == {"status": "ok"}
        assert wrong_type.status_code == 422
        assert wrong_type.json() == {"code": MediaErrorCode.UNSUPPORTED_MIME_TYPE.value}
        assert invalid_quality.status_code == 422
        assert invalid_quality.json() == {"code": MediaErrorCode.UNSUPPORTED_MIME_TYPE.value}
    finally:
        await client.aclose()


@pytest.mark.asyncio
async def test_transform_errors_map_to_public_status_codes() -> None:
    app = create_media_transform_app()
    transformer = AsyncMock()
    transformer.transform_with_quality.side_effect = AppException(MediaErrorCode.FILE_TOO_LARGE, "too large")
    app.state.image_transformer = transformer
    sanitizer = AsyncMock()
    sanitizer.sanitize.side_effect = AppException(MediaErrorCode.MEDIA_TRANSFORM_BUSY, "busy")
    app.state.audio_sanitizer = sanitizer
    client = httpx2.AsyncClient(transport=httpx2.ASGITransport(app=app), base_url="http://media-transform")
    try:
        image_response = await client.post(
            "/v1/image/transform",
            content=b"image",
            headers={
                "content-type": "application/octet-stream",
                "x-media-transform-quality": '{"small_image_quality_threshold_bytes":100,"small_image_quality":80}',
            },
        )
        audio_response = await client.post(
            "/v1/audio/sanitize",
            content=b"audio",
            headers={"content-type": "audio/wav"},
        )

        assert image_response.status_code == 413
        assert image_response.json() == {"code": MediaErrorCode.FILE_TOO_LARGE.value}
        assert audio_response.status_code == 503
        assert audio_response.json() == {"code": MediaErrorCode.MEDIA_TRANSFORM_BUSY.value}
    finally:
        await client.aclose()


@pytest.mark.asyncio
async def test_audio_route_rejects_unknown_content_type() -> None:
    app = create_media_transform_app()
    sanitizer = AsyncMock()
    app.state.audio_sanitizer = sanitizer
    client = httpx2.AsyncClient(transport=httpx2.ASGITransport(app=app), base_url="http://media-transform")
    try:
        response = await client.post(
            "/v1/audio/sanitize",
            content=b"audio",
            headers={"content-type": "application/octet-stream"},
        )
        assert response.status_code == 422
        assert response.json() == {"code": MediaErrorCode.UNSUPPORTED_MIME_TYPE.value}
        sanitizer.sanitize.assert_not_awaited()
    finally:
        await client.aclose()


def test_unrecognized_application_error_maps_to_unsupported_and_unprocessable() -> None:
    error = AppException(ServerErrorCode.INTERNAL_ERROR, "internal")

    assert media_transform_module._media_error(error) is MediaErrorCode.UNSUPPORTED_MIME_TYPE
    assert media_transform_module._error_status(error) == 422


@pytest.mark.asyncio
async def test_lifespan_constructs_and_closes_local_transformers(monkeypatch: pytest.MonkeyPatch) -> None:
    class CloseTrackingService:
        def __init__(self, **_kwargs: object) -> None:
            self.close_calls = 0

        def close(self) -> None:
            self.close_calls += 1

    monkeypatch.setattr(media_transform_module, "PillowImageTransformer", CloseTrackingService)
    monkeypatch.setattr(media_transform_module, "AudioSanitizer", CloseTrackingService)
    app = create_media_transform_app()

    async with app.router.lifespan_context(app):
        image_transformer = app.state.image_transformer
        audio_sanitizer = app.state.audio_sanitizer
        assert image_transformer.close_calls == 0
        assert audio_sanitizer.close_calls == 0

    assert image_transformer.close_calls == 1
    assert audio_sanitizer.close_calls == 1


@pytest.mark.asyncio
async def test_middleware_bypasses_non_http_and_unmanaged_paths() -> None:
    calls: list[str] = []

    async def inner(scope: Scope, _receive: Receive, _send: Send) -> None:
        calls.append(scope["type"] + ":" + scope.get("path", ""))

    middleware = MediaTransformAdmissionMiddleware(inner)

    async def receive() -> Message:
        return {"type": "http.disconnect"}

    async def send(_message: Message) -> None:
        return None

    for scope_type, path in (("lifespan", ""), ("http", "/health")):
        scope: Scope = {
            "type": scope_type,
            "asgi": {"version": "3.0", "spec_version": "2.3"},
            "http_version": "1.1",
            "path": path,
            "method": "GET",
            "scheme": "http",
            "raw_path": path.encode(),
            "query_string": b"",
            "root_path": "",
            "headers": [],
            "client": ("testclient", 1234),
            "server": ("testserver", 80),
        }
        await middleware(scope, receive, send)

    assert calls == ["lifespan:", "http:/health"]


@pytest.mark.asyncio
async def test_middleware_rejects_malformed_content_length_without_reading_body() -> None:
    body_read = False
    statuses: list[int] = []

    async def inner(_scope: Scope, _receive: Receive, _send: Send) -> None:
        raise AssertionError("malformed length reached the application")

    async def receive() -> Message:
        nonlocal body_read
        body_read = True
        return {"type": "http.request", "body": b"unused"}

    async def send(message: Message) -> None:
        if message["type"] == "http.response.start":
            statuses.append(message["status"])

    middleware = MediaTransformAdmissionMiddleware(inner)
    scope: Scope = {
        "type": "http",
        "asgi": {"version": "3.0", "spec_version": "2.3"},
        "http_version": "1.1",
        "path": "/v1/image/transform",
        "method": "POST",
        "scheme": "http",
        "raw_path": b"/v1/image/transform",
        "query_string": b"",
        "root_path": "",
        "headers": [(b"content-length", b"invalid")],
        "client": ("testclient", 1234),
        "server": ("testserver", 80),
    }

    await middleware(scope, receive, send)

    assert not body_read
    assert statuses == [413]


@pytest.mark.asyncio
async def test_middleware_rejects_streamed_oversize_before_response_starts(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def path_body_limit(_path: str) -> int:
        return 2

    monkeypatch.setattr(media_transform_module, "_path_body_limit", path_body_limit)
    app = create_media_transform_app()
    client = httpx2.AsyncClient(transport=httpx2.ASGITransport(app=app), base_url="http://media-transform")

    async def body() -> AsyncIterator[bytes]:
        yield b"abc"

    try:
        response = await client.post("/v1/audio/sanitize", content=body(), headers={"content-type": "audio/wav"})
        assert response.status_code == 413
        assert response.json() == {"code": MediaErrorCode.FILE_TOO_LARGE.value}
    finally:
        await client.aclose()


@pytest.mark.asyncio
async def test_middleware_does_not_send_second_response_after_body_overflow(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def path_body_limit(_path: str) -> int:
        return 1

    monkeypatch.setattr(media_transform_module, "_path_body_limit", path_body_limit)
    sent: list[Message] = []

    async def inner(_scope: Scope, receive: Receive, send: Send) -> None:
        await send({"type": "http.response.start", "status": 200, "headers": []})
        await receive()

    async def receive() -> Message:
        return {"type": "http.request", "body": b"too large"}

    async def send(message: Message) -> None:
        sent.append(message)

    middleware = MediaTransformAdmissionMiddleware(inner)
    scope: Scope = {
        "type": "http",
        "asgi": {"version": "3.0", "spec_version": "2.3"},
        "http_version": "1.1",
        "path": "/v1/audio/sanitize",
        "method": "POST",
        "scheme": "http",
        "raw_path": b"/v1/audio/sanitize",
        "query_string": b"",
        "root_path": "",
        "headers": [],
        "client": ("testclient", 1234),
        "server": ("testserver", 80),
    }

    await middleware(scope, receive, send)

    assert sent == [{"type": "http.response.start", "status": 200, "headers": []}]
