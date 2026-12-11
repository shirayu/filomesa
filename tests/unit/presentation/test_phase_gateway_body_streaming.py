"""Body-streaming contract tests for the setup-to-application host gateway."""

from __future__ import annotations

from collections.abc import AsyncIterator, Callable, Iterator
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from filomesa.presentation import phase_gateway


@pytest.fixture(autouse=True)
def _reset_app_reachable_latch() -> Iterator[None]:
    phase_gateway._app_reachable[0] = False
    yield
    phase_gateway._app_reachable[0] = False


def _stream_of(*chunks: bytes) -> Callable[[], AsyncIterator[bytes]]:
    async def stream() -> AsyncIterator[bytes]:
        for chunk in chunks:
            yield chunk

    return stream


async def _drain(body: object) -> bytes:
    assert not isinstance(body, bytes)
    return b"".join([chunk async for chunk in body])  # type: ignore[attr-defined]


@pytest.mark.asyncio
async def test_gateway_streams_body_to_app_after_latch_without_buffering() -> None:
    phase_gateway._app_reachable[0] = True
    consumed: list[bytes] = []

    async def stream() -> AsyncIterator[bytes]:
        for chunk in (b"a" * 10, b"b" * 10):
            consumed.append(chunk)
            yield chunk

    request = MagicMock()
    request.stream = stream
    request.body = AsyncMock(side_effect=AssertionError("body must not be buffered"))
    request.url.path = "/api/upload"
    request.url.query = ""
    client = MagicMock()

    async def send(_client: object, _request: object, body: object, _upstream: str) -> MagicMock:
        assert consumed == []  # nothing read before the upstream send starts
        assert await _drain(body) == b"a" * 10 + b"b" * 10
        return MagicMock(status_code=200)

    with (
        patch.object(phase_gateway.httpx2, "AsyncClient", return_value=client),
        patch.object(phase_gateway, "_send_to_upstream", side_effect=send),
        patch.object(phase_gateway, "_stream_response", AsyncMock(return_value=object())),
    ):
        await phase_gateway.proxy(request, "api/upload")


@pytest.mark.asyncio
async def test_gateway_replays_small_body_to_app_after_setup_404() -> None:
    request = MagicMock()
    request.stream = _stream_of(b'{"a":', b"1}")
    request.url.path = "/api/thing"
    request.url.query = ""
    setup_response = MagicMock(status_code=404)
    setup_response.aclose = AsyncMock()
    send = AsyncMock(side_effect=[setup_response, MagicMock(status_code=200)])

    with (
        patch.object(phase_gateway.httpx2, "AsyncClient", return_value=MagicMock()),
        patch.object(phase_gateway, "_send_to_upstream", send),
        patch.object(phase_gateway, "_stream_response", AsyncMock(return_value=object())),
    ):
        await phase_gateway.proxy(request, "api/thing")

    assert [call.args[3] for call in send.await_args_list] == ["http://setup-web:41000", "http://app:41000"]
    assert [call.args[2] for call in send.await_args_list] == [b'{"a":1}', b'{"a":1}']


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "chunks",
    [
        (b"x" * (64 * 1024 + 1),),
        (b"x" * (64 * 1024 - 3), b"y" * 5),
        (b"x" * (64 * 1024), b"y" * 5, b"z" * 5),
    ],
)
async def test_gateway_streams_oversized_body_to_app_without_calling_setup_before_latch(
    chunks: tuple[bytes, ...],
) -> None:
    request = MagicMock()
    request.stream = _stream_of(*chunks)
    request.url.path = "/api/upload"
    request.url.query = ""
    sent: list[tuple[str, bytes]] = []

    async def send(_client: object, _request: object, body: object, upstream: str) -> MagicMock:
        sent.append((upstream, await _drain(body)))
        return MagicMock(status_code=200)

    with (
        patch.object(phase_gateway.httpx2, "AsyncClient", return_value=MagicMock()),
        patch.object(phase_gateway, "_send_to_upstream", side_effect=send),
        patch.object(phase_gateway, "_stream_response", AsyncMock(return_value=object())),
    ):
        await phase_gateway.proxy(request, "api/upload")

    assert sent == [("http://app:41000", b"".join(chunks))]
    assert phase_gateway._app_reachable[0] is True
