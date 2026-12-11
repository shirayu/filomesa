"""Contract tests for the setup-to-application host gateway."""

from __future__ import annotations

import importlib
from collections.abc import AsyncIterator, Callable, Iterator
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import httpx2
import pytest

from filomesa.domain.errors.exceptions import AppException
from filomesa.presentation import phase_gateway
from filomesa.presentation.phase_gateway import (
    ProxyPeerSettings,
    _chain_body,
    _forward_headers,
    _resolve_proxy_peer,
    _response_headers,
    _target_url,
)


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
async def test_chain_body_yields_replay_prefix_and_remaining_stream_without_overflow_chunk() -> None:
    assert await _drain(_chain_body([b"prefix"], _stream_of(b"remaining")())) == b"prefixremaining"


def test_gateway_preserves_path_and_query() -> None:
    request = MagicMock()
    request.url.path = "/login"
    request.url.query = "next=%2F"

    assert _target_url("http://app:41000", request) == "http://app:41000/login?next=%2F"


@pytest.mark.parametrize("peer", ["127.0.0.1", "127.0.0.1,::1", "100.88.12.4", "100.88.12.0/24", "2001:db8::1/64"])
def test_proxy_peer_accepts_ip_addresses_and_networks(peer: str) -> None:
    assert ProxyPeerSettings(peer=peer).peer == peer


@pytest.mark.parametrize(
    "peer",
    [
        "",
        "*",
        "0.0.0.0/0",
        "::/0",
        "0.0.0.0",
        "::",
        "100.64.0.0/10",
        "2001:db8::/48",
        "100.64.0.1,127.0.0.1",
        "proxy.local",
    ],
)
def test_proxy_peer_rejects_wildcard_broad_or_invalid_values(peer: str) -> None:
    with pytest.raises(AppException, match="FORWARDED_ALLOW_IPS"):
        ProxyPeerSettings(peer=peer)


def test_gateway_startup_uses_and_validates_forwarded_allow_ips(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("FORWARDED_ALLOW_IPS", "100.88.12.4")
    assert _resolve_proxy_peer() == "100.88.12.4"

    monkeypatch.setenv("FORWARDED_ALLOW_IPS", "*")
    with pytest.raises(AppException, match="FORWARDED_ALLOW_IPS"):
        _resolve_proxy_peer()


def test_gateway_preserves_public_host_and_drops_hop_by_hop_request_headers() -> None:
    request = MagicMock()
    request.headers.items.return_value = [
        ("host", "localhost:41000"),
        ("connection", "keep-alive"),
        ("content-type", "application/json"),
    ]

    assert _forward_headers(request) == {
        "host": "localhost:41000",
        "content-type": "application/json",
    }


def test_gateway_preserves_repeated_end_to_end_response_headers() -> None:
    response = MagicMock()
    response.headers.multi_items.return_value = [
        ("set-cookie", "session=one"),
        ("set-cookie", "refresh=two"),
        ("connection", "close"),
    ]

    assert _response_headers(response) == [
        (b"set-cookie", b"session=one"),
        (b"set-cookie", b"refresh=two"),
    ]


@pytest.mark.asyncio
async def test_gateway_falls_back_to_app_when_setup_service_is_unavailable() -> None:
    request = MagicMock()
    request.stream = _stream_of()
    request.url.path = "/favicon.ico"
    request.url.query = ""
    app_response = MagicMock()
    app_response.status_code = 200
    app_response.headers.multi_items.return_value = []
    app_response.aiter_raw.return_value = iter(())
    app_response.aclose = AsyncMock()
    send = AsyncMock(side_effect=[httpx2.ConnectError("setup unavailable"), app_response])
    client = MagicMock()
    client.aclose = AsyncMock()

    with (
        patch.object(phase_gateway.httpx2, "AsyncClient", return_value=client),
        patch.object(phase_gateway, "_send_to_upstream", send),
    ):
        response = await phase_gateway.proxy(request, "favicon.ico")

    assert response.status_code == 200
    assert send.await_args_list[0].args == (client, request, b"", "http://setup-web:41000")
    assert send.await_args_list[1].args == (client, request, b"", "http://app:41000")
    client.aclose.assert_not_awaited()


@pytest.mark.asyncio
async def test_gateway_keeps_setup_only_paths_unavailable_when_setup_service_is_down() -> None:
    request = MagicMock()
    request.stream = _stream_of()
    request.url.path = "/setup/status"
    request.url.query = ""
    send = AsyncMock(side_effect=httpx2.ConnectError("setup unavailable"))
    client = MagicMock()
    client.aclose = AsyncMock()

    with (
        patch.object(phase_gateway.httpx2, "AsyncClient", return_value=client),
        patch.object(phase_gateway, "_send_to_upstream", send),
    ):
        response = await phase_gateway.proxy(request, "setup/status")

    assert response.status_code == 503
    assert send.await_count == 1
    client.aclose.assert_awaited_once_with()


@pytest.mark.asyncio
async def test_gateway_does_not_retry_app_after_setup_404_when_app_is_unavailable() -> None:
    request = MagicMock()
    request.stream = _stream_of()
    request.url.path = "/favicon.ico"
    request.url.query = ""
    setup_response = MagicMock()
    setup_response.status_code = 404
    setup_response.aclose = AsyncMock()
    send = AsyncMock(side_effect=[setup_response, httpx2.ConnectError("app unavailable")])
    client = MagicMock()
    client.aclose = AsyncMock()

    with (
        patch.object(phase_gateway.httpx2, "AsyncClient", return_value=client),
        patch.object(phase_gateway, "_send_to_upstream", send),
    ):
        response = await phase_gateway.proxy(request, "favicon.ico")

    assert response.status_code == 503
    assert send.await_count == 2
    setup_response.aclose.assert_awaited_once_with()
    client.aclose.assert_awaited_once_with()


@pytest.mark.asyncio
async def test_gateway_serves_setup_screen_for_browser_when_both_services_are_unavailable() -> None:
    request = MagicMock()
    request.stream = _stream_of()
    request.url.path = "/"
    request.url.query = ""
    request.method = "GET"
    request.headers.get.return_value = "text/html,application/xhtml+xml"
    client = MagicMock()
    client.aclose = AsyncMock()
    send = AsyncMock(side_effect=httpx2.ConnectError("services unavailable"))

    with (
        patch.object(phase_gateway.httpx2, "AsyncClient", return_value=client),
        patch.object(phase_gateway, "_setup_fallback_document", return_value="<html>recovery</html>"),
        patch.object(phase_gateway, "_send_to_upstream", send),
    ):
        response = await phase_gateway.proxy(request, "")

    assert response.status_code == 503
    assert response.media_type == "text/html"
    assert response.body == b"<html>recovery</html>"
    client.aclose.assert_awaited_once_with()


def test_setup_fallback_document_tries_setup_html_and_returns_none_when_unavailable(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    static_dir = tmp_path / "setup"
    static_dir.mkdir()
    monkeypatch.setattr(phase_gateway, "_SETUP_STATIC_DIR", static_dir)
    (static_dir / "setup.html").write_text('<script src="./assets/main.js"></script>', encoding="utf-8")

    assert phase_gateway._setup_fallback_document() == ('<script src="/_setup-assets/assets/main.js"></script>')

    (static_dir / "setup.html").unlink()
    assert phase_gateway._setup_fallback_document() is None


@pytest.mark.asyncio
async def test_gateway_stream_response_yields_body_and_closes_upstream_resources() -> None:
    async def chunks() -> AsyncIterator[bytes]:
        yield b"first"
        yield b"second"

    response = MagicMock()
    response.status_code = 206
    response.headers.multi_items.return_value = [("content-type", "text/plain")]
    response.aiter_raw.return_value = chunks()
    response.aclose = AsyncMock()
    client = MagicMock()
    client.aclose = AsyncMock()

    result = await phase_gateway._stream_response(response, client)

    assert result.status_code == 206
    assert [chunk async for chunk in result.body_iterator] == [b"first", b"second"]
    await phase_gateway._close_upstream(response, client)
    response.aclose.assert_awaited_once_with()
    client.aclose.assert_awaited_once_with()


@pytest.mark.asyncio
async def test_gateway_send_to_upstream_builds_streaming_request() -> None:
    request = MagicMock()
    request.method = "POST"
    request.url.path = "/setup/status"
    request.url.query = "verbose=1"
    request.headers.items.return_value = [("content-type", "application/json")]
    upstream_request = object()
    response = object()
    client = MagicMock()
    client.build_request.return_value = upstream_request
    client.send = AsyncMock(return_value=response)

    result = await phase_gateway._send_to_upstream(client, request, b"payload", "http://setup-web:41000")

    assert result is response
    client.build_request.assert_called_once_with(
        "POST",
        "http://setup-web:41000/setup/status?verbose=1",
        headers={"content-type": "application/json"},
        content=b"payload",
    )
    client.send.assert_awaited_once_with(upstream_request, stream=True)


@pytest.mark.asyncio
async def test_gateway_streams_setup_response_when_setup_service_is_available() -> None:
    request = MagicMock()
    request.stream = _stream_of()
    request.url.path = "/setup/status"
    request.url.query = ""
    setup_response = MagicMock(status_code=200)
    client = MagicMock()
    client.aclose = AsyncMock()
    send = AsyncMock(return_value=setup_response)
    streamed = object()

    with (
        patch.object(phase_gateway.httpx2, "AsyncClient", return_value=client),
        patch.object(phase_gateway, "_send_to_upstream", send),
        patch.object(phase_gateway, "_stream_response", AsyncMock(return_value=streamed)) as stream,
    ):
        result = await phase_gateway.proxy(request, "setup/status")

    assert result is streamed
    stream.assert_awaited_once_with(setup_response, client)
    send.assert_awaited_once_with(client, request, b"", "http://setup-web:41000")


@pytest.mark.asyncio
async def test_gateway_closes_setup_response_when_streaming_fails_on_setup_only_path() -> None:
    request = MagicMock()
    request.stream = _stream_of()
    request.url.path = "/setup/status"
    request.url.query = ""
    request.headers.get.return_value = "application/json"
    setup_response = MagicMock(status_code=200)
    setup_response.aclose = AsyncMock()
    client = MagicMock()
    client.aclose = AsyncMock()

    with (
        patch.object(phase_gateway.httpx2, "AsyncClient", return_value=client),
        patch.object(phase_gateway, "_send_to_upstream", AsyncMock(return_value=setup_response)),
        patch.object(phase_gateway, "_stream_response", AsyncMock(side_effect=httpx2.ConnectError("stream failed"))),
    ):
        response = await phase_gateway.proxy(request, "setup/status")

    assert response.status_code == 503
    setup_response.aclose.assert_awaited_once_with()
    client.aclose.assert_awaited_once_with()


@pytest.mark.asyncio
async def test_gateway_uses_app_after_setup_returns_not_found() -> None:
    request = MagicMock()
    request.stream = _stream_of()
    request.url.path = "/favicon.ico"
    request.url.query = ""
    setup_response = MagicMock(status_code=404)
    setup_response.aclose = AsyncMock()
    app_response = MagicMock(status_code=200)
    client = MagicMock()
    send = AsyncMock(side_effect=[setup_response, app_response])
    streamed = object()

    with (
        patch.object(phase_gateway.httpx2, "AsyncClient", return_value=client),
        patch.object(phase_gateway, "_send_to_upstream", send),
        patch.object(phase_gateway, "_stream_response", AsyncMock(return_value=streamed)),
    ):
        result = await phase_gateway.proxy(request, "favicon.ico")

    assert result is streamed
    setup_response.aclose.assert_awaited_once_with()
    assert send.await_args_list[1].args == (client, request, b"", "http://app:41000")


@pytest.mark.asyncio
async def test_gateway_skips_setup_upstream_for_later_requests_after_app_is_reached() -> None:
    request = MagicMock()
    request.stream = _stream_of()
    request.url.path = "/favicon.ico"
    request.url.query = ""
    first_setup_response = MagicMock(status_code=404)
    first_setup_response.aclose = AsyncMock()
    first_app_response = MagicMock(status_code=200)
    second_app_response = MagicMock(status_code=200)
    client = MagicMock()
    send = AsyncMock(side_effect=[first_setup_response, first_app_response, second_app_response])

    with (
        patch.object(phase_gateway.httpx2, "AsyncClient", return_value=client),
        patch.object(phase_gateway, "_send_to_upstream", send),
        patch.object(phase_gateway, "_stream_response", AsyncMock(return_value=object())),
    ):
        await phase_gateway.proxy(request, "favicon.ico")
        await phase_gateway.proxy(request, "favicon.ico")

    assert send.await_count == 3
    assert send.await_args_list[2].args[3] == "http://app:41000"


@pytest.mark.asyncio
async def test_gateway_latches_on_non_2xx_app_response() -> None:
    request = MagicMock()
    request.stream = _stream_of()
    request.url.path = "/favicon.ico"
    request.url.query = ""
    setup_response = MagicMock(status_code=404)
    setup_response.aclose = AsyncMock()
    first_app_response = MagicMock(status_code=500)
    second_app_response = MagicMock(status_code=200)
    client = MagicMock()
    send = AsyncMock(side_effect=[setup_response, first_app_response, second_app_response])

    with (
        patch.object(phase_gateway.httpx2, "AsyncClient", return_value=client),
        patch.object(phase_gateway, "_send_to_upstream", send),
        patch.object(phase_gateway, "_stream_response", AsyncMock(return_value=object())),
    ):
        await phase_gateway.proxy(request, "favicon.ico")
        await phase_gateway.proxy(request, "favicon.ico")

    assert send.await_count == 3
    assert send.await_args_list[2].args[3] == "http://app:41000"


@pytest.mark.asyncio
async def test_gateway_sends_setup_only_paths_directly_to_app_after_latch() -> None:
    request = MagicMock()
    request.stream = _stream_of()
    request.url.path = "/favicon.ico"
    request.url.query = ""
    setup_response = MagicMock(status_code=404)
    setup_response.aclose = AsyncMock()
    first_app_response = MagicMock(status_code=200)
    client = MagicMock()
    send = AsyncMock(side_effect=[setup_response, first_app_response])

    with (
        patch.object(phase_gateway.httpx2, "AsyncClient", return_value=client),
        patch.object(phase_gateway, "_send_to_upstream", send),
        patch.object(phase_gateway, "_stream_response", AsyncMock(return_value=object())),
    ):
        await phase_gateway.proxy(request, "favicon.ico")

    setup_only_request = MagicMock()
    setup_only_request.stream = _stream_of()
    setup_only_request.url.path = "/setup/status"
    setup_only_request.url.query = ""
    setup_only_app_response = MagicMock(status_code=200)
    setup_only_send = AsyncMock(return_value=setup_only_app_response)

    with (
        patch.object(phase_gateway.httpx2, "AsyncClient", return_value=client),
        patch.object(phase_gateway, "_send_to_upstream", setup_only_send),
        patch.object(phase_gateway, "_stream_response", AsyncMock(return_value=object())),
    ):
        await phase_gateway.proxy(setup_only_request, "setup/status")

    setup_only_send.assert_awaited_once()
    assert setup_only_send.await_args_list[0].args[3] == "http://app:41000"
    assert await _drain(setup_only_send.await_args_list[0].args[2]) == b""


@pytest.mark.asyncio
async def test_gateway_does_not_retry_setup_after_latch_when_app_transport_fails() -> None:
    request = MagicMock()
    request.stream = _stream_of()
    request.url.path = "/favicon.ico"
    request.url.query = ""
    setup_response = MagicMock(status_code=404)
    setup_response.aclose = AsyncMock()
    first_app_response = MagicMock(status_code=200)
    client = MagicMock()
    client.aclose = AsyncMock()
    send = AsyncMock(side_effect=[setup_response, first_app_response])

    with (
        patch.object(phase_gateway.httpx2, "AsyncClient", return_value=client),
        patch.object(phase_gateway, "_send_to_upstream", send),
        patch.object(phase_gateway, "_stream_response", AsyncMock(return_value=object())),
    ):
        await phase_gateway.proxy(request, "favicon.ico")

    second_request = MagicMock()
    second_request.stream = _stream_of()
    second_request.url.path = "/favicon.ico"
    second_request.url.query = ""
    second_request.headers.get.return_value = "application/json"
    second_client = MagicMock()
    second_client.aclose = AsyncMock()
    second_send = AsyncMock(side_effect=httpx2.ConnectError("app unavailable"))

    with (
        patch.object(phase_gateway.httpx2, "AsyncClient", return_value=second_client),
        patch.object(phase_gateway, "_send_to_upstream", second_send),
    ):
        response = await phase_gateway.proxy(second_request, "favicon.ico")

    assert response.status_code == 503
    second_send.assert_awaited_once()
    assert second_send.await_args_list[0].args[3] == "http://app:41000"
    second_client.aclose.assert_awaited_once_with()


def test_gateway_mounts_packaged_setup_assets_when_the_directory_exists(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    static_module = importlib.import_module("filomesa.presentation.setup_server.static")
    missing_dir = tmp_path / "missing"
    monkeypatch.setattr(static_module, "get_default_setup_static_dir", lambda: missing_dir)
    importlib.reload(phase_gateway)

    static_dir = tmp_path / "setup"
    static_dir.mkdir()
    monkeypatch.setattr(static_module, "get_default_setup_static_dir", lambda: static_dir)

    reloaded = importlib.reload(phase_gateway)

    assert any(getattr(route, "name", None) == "setup-fallback-assets" for route in reloaded.app.routes)
