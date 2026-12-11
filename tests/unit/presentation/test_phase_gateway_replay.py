"""Replay buffering and peer-check contracts for the setup gateway."""

from __future__ import annotations

from collections.abc import AsyncIterable, AsyncIterator, Callable, Iterator
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from filomesa.presentation import phase_gateway
from filomesa.presentation.phase_gateway import _chain_body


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


async def _drain(body: AsyncIterable[bytes]) -> bytes:
    return b"".join([chunk async for chunk in body])


@pytest.mark.asyncio
async def test_chain_body_yields_overflow_chunk_between_prefix_and_remainder() -> None:
    body = _chain_body([b"bounded"], _stream_of(b"remaining")(), b"overflow")

    assert await _drain(body) == b"boundedoverflowremaining"


@pytest.mark.asyncio
async def test_peer_check_rejects_bad_tokens_and_serves_valid_check_document() -> None:
    invalid = await phase_gateway.peer_check("not-a-valid-token")
    valid = await phase_gateway.peer_check("a" * phase_gateway._PEER_CHECK_TOKEN_LENGTH)

    assert invalid.status_code == 404
    assert invalid.headers["Cache-Control"] == "no-store"
    assert valid.status_code == 200
    assert valid.headers["Cache-Control"] == "no-store"
    assert "Connection check received" in bytes(valid.body).decode()


@pytest.mark.asyncio
async def test_gateway_streams_oversized_replay_body_to_app(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(phase_gateway, "_SETUP_REPLAY_BODY_MAX_BYTES", 3)
    request = MagicMock()
    request.stream = _stream_of(b"abc", b"overflow", b"tail")
    request.url.path = "/api/upload"
    request.url.query = ""
    client = MagicMock()
    client.aclose = AsyncMock()
    app_response = MagicMock(status_code=200)
    send = AsyncMock(return_value=app_response)

    with (
        patch.object(phase_gateway.httpx2, "AsyncClient", return_value=client),
        patch.object(phase_gateway, "_send_to_upstream", send),
        patch.object(phase_gateway, "_stream_response", AsyncMock(return_value=object())),
    ):
        await phase_gateway.proxy(request, "api/upload")

    assert send.await_count == 1
    assert send.await_args is not None
    assert send.await_args.args[3] == "http://app:41000"
    assert await _drain(send.await_args.args[2]) == b"abcoverflowtail"
