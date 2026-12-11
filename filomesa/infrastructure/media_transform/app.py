"""Private HTTP application for image and audio transformation only."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncGenerator, AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, Response, StreamingResponse
from pydantic import ValidationError
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from filomesa.domain.errors.codes import MediaErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.services.image_transformer import TransformedImageVariant
from filomesa.domain.value_objects.media_constraints import AUDIO_MAX_BYTES, IMAGE_MAX_BYTES, AudioMimeType
from filomesa.infrastructure.media.audio_sanitizer import AudioSanitizer
from filomesa.infrastructure.media.image_transformer import PillowImageTransformer
from filomesa.infrastructure.media.remote_transformer import (
    RemoteAudioMetadata,
    RemoteImageMetadata,
    RemoteImageQuality,
    RemoteTransformError,
    RemoteVariantMetadata,
)

_MAX_ACTIVE_REQUESTS = 2


class MediaTransformAdmissionMiddleware:
    """Reject saturated requests before body reads and bound bytes while receiving."""

    def __init__(self, app: ASGIApp) -> None:
        self._app = app
        self._slots = asyncio.Semaphore(_MAX_ACTIVE_REQUESTS)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or scope.get("path") not in {
            "/v1/image/transform",
            "/v1/audio/sanitize",
        }:
            await self._app(scope, receive, send)
            return

        if self._slots.locked():
            await _send_error(
                scope,
                receive,
                send,
                503,
                MediaErrorCode.MEDIA_TRANSFORM_BUSY,
            )
            return
        await self._slots.acquire()
        received = 0
        response_started = False

        async def bounded_receive() -> Message:
            nonlocal received
            message = await receive()
            if message["type"] == "http.request":
                received += len(message.get("body", b""))
                if received > _path_body_limit(scope["path"]):
                    raise _BodyTooLargeError
            return message

        async def tracked_send(message: Message) -> None:
            nonlocal response_started
            if message["type"] == "http.response.start":
                response_started = True
            await send(message)

        try:
            content_length = _content_length(scope)
            if content_length is not None and content_length > _path_body_limit(scope["path"]):
                await _send_error(scope, receive, send, 413, MediaErrorCode.FILE_TOO_LARGE)
                return
            try:
                await self._app(scope, bounded_receive, tracked_send)
            except _BodyTooLargeError:
                if not response_started:
                    await _send_error(scope, receive, send, 413, MediaErrorCode.FILE_TOO_LARGE)
        finally:
            self._slots.release()


def create_media_transform_app() -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncGenerator[None]:
        image_transformer = PillowImageTransformer(max_workers=2, queue_limit=0)
        audio_sanitizer = AudioSanitizer(max_workers=2, queue_limit=0)
        app.state.image_transformer = image_transformer
        app.state.audio_sanitizer = audio_sanitizer
        try:
            yield
        finally:
            image_transformer.close()
            audio_sanitizer.close()

    app = FastAPI(title="Media Transform", docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)
    app.add_middleware(MediaTransformAdmissionMiddleware)

    @app.get("/health")
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.post("/v1/image/transform")
    async def transform_image(request: Request) -> Response:
        raw_data = await request.body()
        if request.headers.get("content-type") != "application/octet-stream":
            return _error_response(MediaErrorCode.UNSUPPORTED_MIME_TYPE, 422)
        quality_header = request.headers.get("x-media-transform-quality")
        try:
            quality = RemoteImageQuality.model_validate_json(quality_header or "")
        except ValidationError:
            return _error_response(MediaErrorCode.UNSUPPORTED_MIME_TYPE, 422)
        try:
            variants: tuple[
                TransformedImageVariant, ...
            ] = await request.app.state.image_transformer.transform_with_quality(
                raw_data,
                small_image_quality_threshold_bytes=quality.small_image_quality_threshold_bytes,
                small_image_quality=quality.small_image_quality,
            )
        except AppException as error:
            return _error_response(_media_error(error), _error_status(error))
        metadata = RemoteImageMetadata(
            variants=tuple(
                RemoteVariantMetadata(
                    kind=variant.kind,
                    content_type=variant.content_type,
                    extension=variant.extension,
                    properties=variant.properties,
                    size_bytes=len(variant.data),
                )
                for variant in variants
            )
        )
        return StreamingResponse(
            _variant_bytes(variants),
            media_type="application/octet-stream",
            headers={"x-media-transform-result": metadata.model_dump_json()},
        )

    @app.post("/v1/audio/sanitize")
    async def sanitize_audio(request: Request) -> Response:
        raw_data = await request.body()
        content_type = request.headers.get("content-type", "")
        if content_type not in {item.value for item in AudioMimeType}:
            return _error_response(MediaErrorCode.UNSUPPORTED_MIME_TYPE, 422)
        try:
            data, final_type, extension, properties = await request.app.state.audio_sanitizer.sanitize(
                content_type,
                raw_data,
            )
        except AppException as error:
            return _error_response(_media_error(error), _error_status(error))
        metadata = RemoteAudioMetadata(
            content_type=final_type,
            extension=extension,
            properties=properties,
            size_bytes=len(data),
        )
        return StreamingResponse(
            _one_chunk(data),
            media_type="application/octet-stream",
            headers={"x-media-transform-result": metadata.model_dump_json()},
        )

    return app


async def _variant_bytes(variants: tuple[TransformedImageVariant, ...]) -> AsyncIterator[bytes]:
    for variant in variants:
        yield variant.data


async def _one_chunk(data: bytes) -> AsyncIterator[bytes]:
    yield data


def _error_response(code: MediaErrorCode, status_code: int) -> JSONResponse:
    return JSONResponse(
        status_code=status_code,
        content=RemoteTransformError(code=code).model_dump(mode="json"),
    )


def _media_error(error: AppException) -> MediaErrorCode:
    if isinstance(error.error_code, MediaErrorCode):
        return error.error_code
    return MediaErrorCode.UNSUPPORTED_MIME_TYPE


def _error_status(error: AppException) -> int:
    code = _media_error(error)
    if code is MediaErrorCode.MEDIA_TRANSFORM_BUSY:
        return 503
    if code is MediaErrorCode.FILE_TOO_LARGE:
        return 413
    return 422


async def _send_error(
    _scope: Scope,
    _receive: Receive,
    send: Send,
    status_code: int,
    code: MediaErrorCode,
) -> None:
    body = RemoteTransformError(code=code).model_dump_json().encode("utf-8")
    await send(
        {
            "type": "http.response.start",
            "status": status_code,
            "headers": [(b"content-type", b"application/json"), (b"content-length", str(len(body)).encode())],
        }
    )
    await send({"type": "http.response.body", "body": body})


def _content_length(scope: Scope) -> int | None:
    for key, value in scope.get("headers", []):
        if key.lower() == b"content-length":
            try:
                parsed = int(value)
            except ValueError:
                return _path_body_limit(scope["path"]) + 1
            return parsed
    return None


def _path_body_limit(path: str) -> int:
    return IMAGE_MAX_BYTES if path == "/v1/image/transform" else AUDIO_MAX_BYTES


class _BodyTooLargeError(Exception):
    pass


app = create_media_transform_app()
