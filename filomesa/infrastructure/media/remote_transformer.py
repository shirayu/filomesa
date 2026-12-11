"""Bounded HTTP adapters for the private media-transform service."""

from __future__ import annotations

import json

import httpx2
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from filomesa.domain.errors.codes import MediaErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.services.audio_sanitizer import AudioSanitizerInterface
from filomesa.domain.services.image_transformer import ImageTransformerInterface, TransformedImageVariant
from filomesa.domain.services.media_storage import AudioProperties
from filomesa.domain.value_objects.identifiers import ByteSize
from filomesa.domain.value_objects.media_asset import ImageProperties, MediaVariantKind
from filomesa.domain.value_objects.media_constraints import AUDIO_MAX_BYTES, IMAGE_MAX_BYTES
from filomesa.infrastructure.config.bounded_offload import (
    MEDIA_TRANSFORM_HTTP_CONNECT_TIMEOUT_SECONDS,
    MEDIA_TRANSFORM_HTTP_POOL_TIMEOUT_SECONDS,
    MEDIA_TRANSFORM_HTTP_READ_TIMEOUT_SECONDS,
    MEDIA_TRANSFORM_HTTP_REQUEST_TIMEOUT_SECONDS,
    MEDIA_TRANSFORM_HTTP_WRITE_TIMEOUT_SECONDS,
)

_IMAGE_RESPONSE_MAX_BYTES = IMAGE_MAX_BYTES * 2


class RemoteImageQuality(BaseModel):
    model_config = ConfigDict(frozen=True)

    small_image_quality_threshold_bytes: ByteSize
    small_image_quality: int = Field(ge=1, le=100)


class RemoteVariantMetadata(BaseModel):
    model_config = ConfigDict(frozen=True)

    kind: MediaVariantKind
    content_type: str
    extension: str
    properties: ImageProperties
    size_bytes: ByteSize


class RemoteImageMetadata(BaseModel):
    model_config = ConfigDict(frozen=True)

    variants: tuple[RemoteVariantMetadata, ...]


class RemoteAudioMetadata(BaseModel):
    model_config = ConfigDict(frozen=True)

    content_type: str
    extension: str
    properties: AudioProperties | None
    size_bytes: ByteSize


class RemoteTransformError(BaseModel):
    model_config = ConfigDict(frozen=True)

    code: MediaErrorCode


class RemoteMediaTransformClient:
    """Own the finite connection pool shared by image and audio adapters."""

    def __init__(self, endpoint: str, *, client: httpx2.AsyncClient | None = None) -> None:
        self._endpoint = endpoint.rstrip("/")
        self._client = client or httpx2.AsyncClient(
            limits=httpx2.Limits(max_connections=2, max_keepalive_connections=2),
            timeout=httpx2.Timeout(
                MEDIA_TRANSFORM_HTTP_REQUEST_TIMEOUT_SECONDS,
                connect=MEDIA_TRANSFORM_HTTP_CONNECT_TIMEOUT_SECONDS,
                pool=MEDIA_TRANSFORM_HTTP_POOL_TIMEOUT_SECONDS,
                write=MEDIA_TRANSFORM_HTTP_WRITE_TIMEOUT_SECONDS,
                read=MEDIA_TRANSFORM_HTTP_READ_TIMEOUT_SECONDS,
            ),
        )

    async def transform_image(
        self, raw_data: bytes, quality: RemoteImageQuality
    ) -> tuple[TransformedImageVariant, ...]:
        if len(raw_data) > IMAGE_MAX_BYTES:
            raise AppException(MediaErrorCode.FILE_TOO_LARGE, "Image exceeds the supported size")
        response = await self._post(
            "/v1/image/transform",
            raw_data,
            headers={
                "content-type": "application/octet-stream",
                "x-media-transform-quality": quality.model_dump_json(),
            },
        )
        status_code, headers, response_body = response
        self._raise_for_status(status_code, headers, response_body)
        metadata = self._metadata(headers, "x-media-transform-result", RemoteImageMetadata)
        offset = 0
        variants: list[TransformedImageVariant] = []
        for item in metadata.variants:
            end = offset + item.size_bytes
            if end > len(response_body):
                raise self._busy("Media transform response was truncated")
            variants.append(
                TransformedImageVariant(
                    kind=item.kind,
                    data=response_body[offset:end],
                    content_type=item.content_type,
                    extension=item.extension,
                    properties=item.properties,
                )
            )
            offset = end
        if offset != len(response_body) or not variants:
            raise self._busy("Media transform response did not match its metadata")
        return tuple(variants)

    async def sanitize_audio(
        self, content_type: str, raw_data: bytes
    ) -> tuple[bytes, str, str, AudioProperties | None]:
        if len(raw_data) > AUDIO_MAX_BYTES:
            raise AppException(MediaErrorCode.FILE_TOO_LARGE, "Audio exceeds the supported size")
        response = await self._post(
            "/v1/audio/sanitize",
            raw_data,
            headers={"content-type": content_type},
        )
        status_code, headers, response_body = response
        self._raise_for_status(status_code, headers, response_body)
        metadata = self._metadata(headers, "x-media-transform-result", RemoteAudioMetadata)
        if metadata.size_bytes != len(response_body):
            raise self._busy("Media transform response did not match its metadata")
        return response_body, metadata.content_type, metadata.extension, metadata.properties

    async def aclose(self) -> None:
        await self._client.aclose()

    async def _post(self, path: str, raw_data: bytes, *, headers: dict[str, str]) -> tuple[int, dict[str, str], bytes]:
        response_limit = _IMAGE_RESPONSE_MAX_BYTES if path == "/v1/image/transform" else AUDIO_MAX_BYTES
        try:
            async with self._client.stream(
                "POST",
                f"{self._endpoint}{path}",
                content=raw_data,
                headers=headers,
            ) as response:
                body = bytearray()
                async for chunk in response.aiter_bytes():
                    if len(body) + len(chunk) > response_limit:
                        raise self._busy("Media transform response exceeded its byte limit")
                    body.extend(chunk)
                return response.status_code, dict(response.headers), bytes(body)
        except httpx2.TimeoutException as error:
            raise self._busy("Media transform service timed out") from error
        except httpx2.HTTPError as error:
            raise self._busy("Media transform service is unavailable") from error

    def _raise_for_status(self, status_code: int, headers: dict[str, str], content: bytes) -> None:
        if status_code == 503:
            raise AppException(MediaErrorCode.MEDIA_TRANSFORM_BUSY, "Media transform service is busy")
        if status_code >= 500:
            raise AppException(MediaErrorCode.MEDIA_TRANSFORM_BUSY, "Media transform service failed")
        if status_code != 200:
            try:
                error = RemoteTransformError.model_validate_json(content)
            except (ValidationError, ValueError) as parse_error:
                raise self._busy("Media transform service returned an invalid error") from parse_error
            raise AppException(error.code, "Media could not be transformed")

    @staticmethod
    def _metadata[T: BaseModel](headers: dict[str, str], header: str, model: type[T]) -> T:
        value = headers.get(header)
        if value is None:
            raise RemoteMediaTransformClient._busy("Media transform service omitted response metadata")
        try:
            decoded = json.loads(value)
            return model.model_validate(decoded)
        except (ValueError, ValidationError) as error:
            raise RemoteMediaTransformClient._busy("Media transform service returned invalid metadata") from error

    @staticmethod
    def _busy(message: str) -> AppException:
        return AppException(MediaErrorCode.MEDIA_TRANSFORM_BUSY, message)


class RemoteImageTransformer(ImageTransformerInterface):
    def __init__(self, client: RemoteMediaTransformClient, quality: RemoteImageQuality) -> None:
        self._client = client
        self._quality = quality

    async def transform(self, raw_data: bytes) -> tuple[TransformedImageVariant, ...]:
        return await self._client.transform_image(raw_data, self._quality)

    def close(self) -> None:
        """The shared HTTP client is closed by application lifecycle."""


class RemoteAudioSanitizer(AudioSanitizerInterface):
    def __init__(self, client: RemoteMediaTransformClient) -> None:
        self._client = client

    async def sanitize(self, content_type: str, raw_data: bytes) -> tuple[bytes, str, str, AudioProperties | None]:
        return await self._client.sanitize_audio(content_type, raw_data)

    def close(self) -> None:
        """The shared HTTP client is closed by application lifecycle."""
