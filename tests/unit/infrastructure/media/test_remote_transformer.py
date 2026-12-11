"""Remote media transport contracts and failure mapping."""

import httpx2
import pytest

from filomesa.domain.errors.codes import MediaErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.services.media_storage import AudioProperties
from filomesa.domain.value_objects.media_asset import ImageProperties, MediaVariantKind
from filomesa.infrastructure.media import remote_transformer as remote_transformer_module
from filomesa.infrastructure.media.remote_transformer import (
    RemoteAudioMetadata,
    RemoteAudioSanitizer,
    RemoteImageMetadata,
    RemoteImageQuality,
    RemoteImageTransformer,
    RemoteMediaTransformClient,
    RemoteVariantMetadata,
)


@pytest.mark.asyncio
async def test_remote_image_response_splits_variants_and_sends_live_quality() -> None:
    async def respond(request: httpx2.Request) -> httpx2.Response:
        assert request.url.path == "/v1/image/transform"
        assert request.headers["content-type"] == "application/octet-stream"
        assert RemoteImageQuality.model_validate_json(request.headers["x-media-transform-quality"]) == (
            RemoteImageQuality(small_image_quality_threshold_bytes=1234, small_image_quality=77)
        )
        metadata = RemoteImageMetadata(
            variants=(
                RemoteVariantMetadata(
                    kind=MediaVariantKind.ORIGINAL,
                    content_type="image/avif",
                    extension="avif",
                    properties=ImageProperties(width=4, height=3),
                    size_bytes=5,
                ),
                RemoteVariantMetadata(
                    kind=MediaVariantKind.THUMBNAIL,
                    content_type="image/avif",
                    extension="avif",
                    properties=ImageProperties(width=2, height=2),
                    size_bytes=6,
                ),
            )
        )
        return httpx2.Response(
            200,
            content=b"firstsecond",
            headers={"x-media-transform-result": metadata.model_dump_json()},
        )

    transport = httpx2.AsyncClient(transport=httpx2.MockTransport(respond))
    client = RemoteMediaTransformClient("http://media-transform:41001", client=transport)
    try:
        variants = await client.transform_image(
            b"image-bytes",
            RemoteImageQuality(small_image_quality_threshold_bytes=1234, small_image_quality=77),
        )
        assert [item.data for item in variants] == [b"first", b"second"]
    finally:
        await client.aclose()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("response", "expected"),
    [
        (httpx2.Response(503), MediaErrorCode.MEDIA_TRANSFORM_BUSY),
        (httpx2.Response(500), MediaErrorCode.MEDIA_TRANSFORM_BUSY),
        (
            httpx2.Response(422, json={"code": MediaErrorCode.UNSUPPORTED_MIME_TYPE.value}),
            MediaErrorCode.UNSUPPORTED_MIME_TYPE,
        ),
        (httpx2.Response(400, content=b"invalid error"), MediaErrorCode.MEDIA_TRANSFORM_BUSY),
        (httpx2.Response(200, content=b"broken"), MediaErrorCode.MEDIA_TRANSFORM_BUSY),
        (
            httpx2.Response(200, headers={"x-media-transform-result": "{"}),
            MediaErrorCode.MEDIA_TRANSFORM_BUSY,
        ),
    ],
)
async def test_remote_service_status_and_malformed_results_map_to_domain_errors(
    response: httpx2.Response,
    expected: MediaErrorCode,
) -> None:
    async def respond(_request: httpx2.Request) -> httpx2.Response:
        return response

    transport = httpx2.AsyncClient(transport=httpx2.MockTransport(respond))
    client = RemoteMediaTransformClient("http://media-transform:41001", client=transport)
    try:
        with pytest.raises(AppException) as error:
            await client.transform_image(
                b"image-bytes",
                RemoteImageQuality(small_image_quality_threshold_bytes=1, small_image_quality=75),
            )
        assert error.value.error_code is expected
    finally:
        await client.aclose()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("metadata_size", "body", "message"),
    [
        (4, b"abc", "truncated"),
        (2, b"abc", "did not match"),
        (0, b"", "did not match"),
    ],
)
async def test_remote_image_rejects_variant_metadata_that_does_not_match_body(
    metadata_size: int, body: bytes, message: str
) -> None:
    metadata = RemoteImageMetadata(
        variants=(
            RemoteVariantMetadata(
                kind=MediaVariantKind.ORIGINAL,
                content_type="image/avif",
                extension="avif",
                properties=ImageProperties(width=1, height=1),
                size_bytes=metadata_size,
            ),
        )
        if metadata_size
        else ()
    )

    async def respond(_request: httpx2.Request) -> httpx2.Response:
        return httpx2.Response(200, content=body, headers={"x-media-transform-result": metadata.model_dump_json()})

    transport = httpx2.AsyncClient(transport=httpx2.MockTransport(respond))
    client = RemoteMediaTransformClient("http://media-transform:41001", client=transport)
    try:
        with pytest.raises(AppException, match=message) as error:
            await client.transform_image(
                b"image-bytes",
                RemoteImageQuality(small_image_quality_threshold_bytes=1, small_image_quality=75),
            )
        assert error.value.error_code is MediaErrorCode.MEDIA_TRANSFORM_BUSY
    finally:
        await client.aclose()


@pytest.mark.asyncio
async def test_remote_audio_response_maps_metadata_and_preserves_properties() -> None:
    metadata = RemoteAudioMetadata(
        content_type="audio/wav",
        extension="wav",
        properties=AudioProperties(duration_seconds=1.25),
        size_bytes=5,
    )

    async def respond(request: httpx2.Request) -> httpx2.Response:
        assert request.url.path == "/v1/audio/sanitize"
        assert request.headers["content-type"] == "audio/wav"
        return httpx2.Response(
            200,
            content=b"clean",
            headers={"x-media-transform-result": metadata.model_dump_json()},
        )

    transport = httpx2.AsyncClient(transport=httpx2.MockTransport(respond))
    client = RemoteMediaTransformClient("http://media-transform:41001", client=transport)
    try:
        assert await client.sanitize_audio("audio/wav", b"raw") == (
            b"clean",
            "audio/wav",
            "wav",
            AudioProperties(duration_seconds=1.25),
        )
    finally:
        await client.aclose()


@pytest.mark.asyncio
async def test_remote_audio_rejects_metadata_size_mismatch() -> None:
    metadata = RemoteAudioMetadata(content_type="audio/wav", extension="wav", properties=None, size_bytes=4)

    async def respond(_request: httpx2.Request) -> httpx2.Response:
        return httpx2.Response(200, content=b"clean", headers={"x-media-transform-result": metadata.model_dump_json()})

    transport = httpx2.AsyncClient(transport=httpx2.MockTransport(respond))
    client = RemoteMediaTransformClient("http://media-transform:41001", client=transport)
    try:
        with pytest.raises(AppException, match="did not match") as error:
            await client.sanitize_audio("audio/wav", b"raw")
        assert error.value.error_code is MediaErrorCode.MEDIA_TRANSFORM_BUSY
    finally:
        await client.aclose()


@pytest.mark.asyncio
async def test_remote_client_rejects_oversized_request_bodies_before_transport(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(remote_transformer_module, "IMAGE_MAX_BYTES", 2)
    monkeypatch.setattr(remote_transformer_module, "AUDIO_MAX_BYTES", 2)
    transport = httpx2.AsyncClient(transport=httpx2.MockTransport(lambda _request: pytest.fail("transport called")))
    client = RemoteMediaTransformClient("http://media-transform:41001", client=transport)
    quality = RemoteImageQuality(small_image_quality_threshold_bytes=1, small_image_quality=75)
    try:
        with pytest.raises(AppException) as image_error:
            await client.transform_image(b"abc", quality)
        with pytest.raises(AppException) as audio_error:
            await client.sanitize_audio("audio/wav", b"abc")
        assert image_error.value.error_code is MediaErrorCode.FILE_TOO_LARGE
        assert audio_error.value.error_code is MediaErrorCode.FILE_TOO_LARGE
    finally:
        await client.aclose()


@pytest.mark.asyncio
@pytest.mark.parametrize("error", [httpx2.ReadTimeout("timed out"), httpx2.ConnectError("offline")])
async def test_remote_post_maps_timeout_and_transport_errors_to_busy(error: httpx2.HTTPError) -> None:
    async def respond(request: httpx2.Request) -> httpx2.Response:
        raise error

    transport = httpx2.AsyncClient(transport=httpx2.MockTransport(respond))
    client = RemoteMediaTransformClient("http://media-transform:41001", client=transport)
    try:
        with pytest.raises(AppException) as result:
            await client.sanitize_audio("audio/wav", b"audio")
        assert result.value.error_code is MediaErrorCode.MEDIA_TRANSFORM_BUSY
    finally:
        await client.aclose()


@pytest.mark.asyncio
async def test_remote_post_rejects_response_over_configured_byte_limit(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(remote_transformer_module, "AUDIO_MAX_BYTES", 3)

    async def respond(_request: httpx2.Request) -> httpx2.Response:
        return httpx2.Response(200, content=b"four")

    transport = httpx2.AsyncClient(transport=httpx2.MockTransport(respond))
    client = RemoteMediaTransformClient("http://media-transform:41001", client=transport)
    try:
        with pytest.raises(AppException, match="exceeded") as result:
            await client.sanitize_audio("audio/wav", b"a")
        assert result.value.error_code is MediaErrorCode.MEDIA_TRANSFORM_BUSY
    finally:
        await client.aclose()


@pytest.mark.asyncio
async def test_remote_transformer_adapters_delegate_to_shared_client() -> None:
    class ClientStub:
        async def transform_image(self, raw_data: bytes, quality: RemoteImageQuality) -> tuple[()]:
            self.image_call = (raw_data, quality)
            return ()

        async def sanitize_audio(self, content_type: str, raw_data: bytes) -> tuple[bytes, str, str, None]:
            self.audio_call = (content_type, raw_data)
            return b"clean", content_type, "wav", None

    stub = ClientStub()
    quality = RemoteImageQuality(small_image_quality_threshold_bytes=12, small_image_quality=80)
    image_transformer = RemoteImageTransformer(stub, quality)  # pyright: ignore[reportArgumentType] # The focused stub records adapter calls without implementing unrelated client methods.
    audio_sanitizer = RemoteAudioSanitizer(stub)  # pyright: ignore[reportArgumentType] # The focused stub records adapter calls without implementing unrelated client methods.

    assert await image_transformer.transform(b"image") == ()
    assert await audio_sanitizer.sanitize("audio/wav", b"audio") == (b"clean", "audio/wav", "wav", None)
    assert stub.image_call == (b"image", quality)
    assert stub.audio_call == ("audio/wav", b"audio")


@pytest.mark.asyncio
async def test_remote_connection_failure_maps_to_busy_without_fallback() -> None:
    async def respond(request: httpx2.Request) -> httpx2.Response:
        raise httpx2.ConnectError("offline", request=request)

    transport = httpx2.AsyncClient(transport=httpx2.MockTransport(respond))
    client = RemoteMediaTransformClient("http://media-transform:41001", client=transport)
    try:
        with pytest.raises(AppException) as error:
            await client.sanitize_audio("audio/wav", b"audio")
        assert error.value.error_code is MediaErrorCode.MEDIA_TRANSFORM_BUSY
    finally:
        await client.aclose()
