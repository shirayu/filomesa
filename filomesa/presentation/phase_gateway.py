"""Host-facing gateway for the setup and normal application phases."""

from __future__ import annotations

from collections.abc import AsyncIterable, AsyncIterator
from ipaddress import ip_network
from os import environ
from pathlib import Path
from typing import Final

import httpx2
from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse, StreamingResponse
from pydantic import BaseModel, field_validator
from starlette.background import BackgroundTask
from starlette.staticfiles import StaticFiles

from filomesa.domain.constants import GatewayTimeoutSettings
from filomesa.domain.errors.codes import ServerErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.presentation.setup_server.static import get_default_setup_static_dir

_SETUP_UPSTREAM: Final = "http://setup-web:41000"
_APP_UPSTREAM: Final = "http://app:41000"
_HOP_BY_HOP_HEADERS: Final = frozenset(
    {
        "connection",
        "keep-alive",
        "proxy-authenticate",
        "proxy-authorization",
        "te",
        "trailer",
        "transfer-encoding",
        "upgrade",
    }
)
# Largest request body held in memory before the app is known to be reachable.
# setup-web only accepts small JSON bodies, so a larger body can never be meant
# for it and is streamed straight to the app instead.
_SETUP_REPLAY_BODY_MAX_BYTES: Final = 64 * 1024
_SETUP_ONLY_PREFIXES: Final = ("/setup/",)
_SETUP_ASSET_PREFIX: Final = "/_setup-assets"
_SETUP_STATIC_DIR: Final = get_default_setup_static_dir()
_DEFAULT_PROXY_PEER: Final = "127.0.0.1,::1"
_PEER_CHECK_TOKEN_LENGTH: Final = 32
_PEER_CHECK_DOCUMENT: Final = """<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta name="robots" content="noindex, nofollow">
  <title>Connection check received</title>
</head>
<body>
  <main>
    <h1>Connection check received</h1>
    <p>Return to the terminal to continue.</p>
  </main>
</body>
</html>"""


class ProxyPeerSettings(BaseModel):
    """Validated forwarded-header trust boundary for the host-facing gateway."""

    peer: str

    @field_validator("peer")
    @classmethod
    def validate_peer(cls, value: str) -> str:
        """Accept one IP address or narrow network, never a wildcard or all-address trust."""
        if value == _DEFAULT_PROXY_PEER:
            return value
        if not value or value != value.strip() or "," in value or "*" in value:
            raise AppException(
                ServerErrorCode.CONFIGURATION_ERROR,
                "FORWARDED_ALLOW_IPS must be one IP address or CIDR.",
            )
        try:
            network = ip_network(value, strict=False)
        except ValueError as exc:
            raise AppException(
                ServerErrorCode.CONFIGURATION_ERROR,
                "FORWARDED_ALLOW_IPS must be one IP address or CIDR.",
            ) from exc
        minimum_prefix = 24 if network.version == 4 else 64
        if network.prefixlen < minimum_prefix or network.network_address.is_unspecified:
            raise AppException(
                ServerErrorCode.CONFIGURATION_ERROR,
                "FORWARDED_ALLOW_IPS must be one peer or a narrow network.",
            )
        return value


def _resolve_proxy_peer() -> str:
    """Validate the forwarded-header trust value before the ASGI server starts."""
    return ProxyPeerSettings(peer=environ.get("FORWARDED_ALLOW_IPS", _DEFAULT_PROXY_PEER)).peer


_PROXY_PEER: Final = _resolve_proxy_peer()

_app_reachable: Final = [False]

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
if _SETUP_STATIC_DIR.is_dir():
    app.mount(_SETUP_ASSET_PREFIX, StaticFiles(directory=_SETUP_STATIC_DIR), name="setup-fallback-assets")


@app.api_route(
    "/.filomesa-peer-check-{token}",
    methods=["GET", "HEAD"],
    response_class=HTMLResponse,
    response_model=None,
)
async def peer_check(token: str) -> HTMLResponse:
    """Confirm the browser reached this gateway without loading the application UI."""
    if len(token) != _PEER_CHECK_TOKEN_LENGTH or any(character not in "0123456789abcdef" for character in token):
        return HTMLResponse("Not Found", status_code=404, headers={"Cache-Control": "no-store"})
    return HTMLResponse(_PEER_CHECK_DOCUMENT, headers={"Cache-Control": "no-store"})


def _setup_fallback_document() -> str | None:
    """Load the packaged setup page and make its relative assets gateway-safe."""
    document = None
    for filename in ("index.html", "setup.html"):
        try:
            document = (Path(_SETUP_STATIC_DIR) / filename).read_text(encoding="utf-8")
        except OSError:
            continue
        break
    if document is None:
        return None
    return document.replace("./assets/", f"{_SETUP_ASSET_PREFIX}/assets/")


def _starting_response(request: Request) -> HTMLResponse | JSONResponse:
    """Return the setup UI to browsers and retain JSON for API callers."""
    accept = request.headers.get("accept", "")
    document = _setup_fallback_document()
    if "text/html" in accept and document is not None:
        return HTMLResponse(document, status_code=503, headers={"Cache-Control": "no-store"})
    return JSONResponse({"detail": "The deployment is still starting."}, status_code=503)


def _target_url(upstream: str, request: Request) -> str:
    """Build an upstream URL while preserving the caller's path and query."""
    return f"{upstream}{request.url.path}{('?' + request.url.query) if request.url.query else ''}"


def _forward_headers(request: Request) -> dict[str, str]:
    """Forward end-to-end headers while retaining the public authority."""
    return {key: value for key, value in request.headers.items() if key.lower() not in _HOP_BY_HOP_HEADERS}


def _response_headers(response: httpx2.Response) -> list[tuple[bytes, bytes]]:
    """Preserve repeated response headers such as Set-Cookie."""
    return [
        (key.encode("latin-1"), value.encode("latin-1"))
        for key, value in response.headers.multi_items()
        if key.lower() not in _HOP_BY_HOP_HEADERS
    ]


async def _close_upstream(response: httpx2.Response, client: httpx2.AsyncClient) -> None:
    """Close both the streamed response and its per-request client."""
    await response.aclose()
    await client.aclose()


async def _stream_response(response: httpx2.Response, client: httpx2.AsyncClient) -> StreamingResponse:
    """Convert an open upstream response into a lifecycle-safe ASGI response."""

    async def body() -> AsyncIterator[bytes]:
        async for chunk in response.aiter_raw():
            yield chunk

    result = StreamingResponse(
        body(),
        status_code=response.status_code,
        background=BackgroundTask(_close_upstream, response, client),
    )
    result.raw_headers = _response_headers(response)
    return result


async def _chain_body(
    head: list[bytes], rest: AsyncIterator[bytes], overflow_chunk: bytes | None = None
) -> AsyncIterator[bytes]:
    """Yield the replay prefix, optional in-flight overflow chunk, and remaining body."""
    for chunk in head:
        yield chunk
    if overflow_chunk is not None:
        yield overflow_chunk
    async for chunk in rest:
        yield chunk


async def _read_replayable_body(request: Request) -> tuple[bytes | None, AsyncIterable[bytes]]:
    """Buffer at most the replay limit; return (bytes, _) when it fits, else (None, stream).

    When the body exceeds the limit, the returned stream yields the bounded replay
    prefix, the current ASGI chunk, and the unread remainder without adding the
    overflow chunk to the replay buffer.
    """
    stream = request.stream().__aiter__()
    head: list[bytes] = []
    size = 0
    async for chunk in stream:
        if size + len(chunk) > _SETUP_REPLAY_BODY_MAX_BYTES:
            return None, _chain_body(head, stream, chunk)
        head.append(chunk)
        size += len(chunk)
    return b"".join(head), _chain_body([], stream)


async def _send_to_upstream(
    client: httpx2.AsyncClient,
    request: Request,
    body: bytes | AsyncIterable[bytes],
    upstream: str,
) -> httpx2.Response:
    """Open a streamed upstream response for one incoming request."""
    upstream_request = client.build_request(
        request.method,
        _target_url(upstream, request),
        headers=_forward_headers(request),
        content=body,
    )
    return await client.send(upstream_request, stream=True)


async def _send_to_app_and_latch(
    client: httpx2.AsyncClient, request: Request, body: bytes | AsyncIterable[bytes]
) -> StreamingResponse | HTMLResponse | JSONResponse:
    """Forward to the app; any HTTP response latches the one-way handoff."""
    try:
        app_response = await _send_to_upstream(client, request, body, _APP_UPSTREAM)
    except httpx2.HTTPError:
        await client.aclose()
        return _starting_response(request)
    _app_reachable[0] = True
    return await _stream_response(app_response, client)


async def _proxy_before_latch(
    client: httpx2.AsyncClient, request: Request
) -> StreamingResponse | HTMLResponse | JSONResponse:
    """Try setup-web first, replaying a small body to the app on a 404 fallback."""
    body, oversized_stream = await _read_replayable_body(request)
    if body is None:
        # Too large to be a setup-web request and impossible to replay: go to the app.
        return await _send_to_app_and_latch(client, request, oversized_stream)

    setup_response: httpx2.Response | None = None
    setup_fallback_selected = False
    try:
        setup_response = await _send_to_upstream(client, request, body, _SETUP_UPSTREAM)
        setup_is_fallback = setup_response.status_code == 404 and not request.url.path.startswith(_SETUP_ONLY_PREFIXES)
        if not setup_is_fallback:
            return await _stream_response(setup_response, client)
        setup_fallback_selected = True
        await setup_response.aclose()
        setup_response = None

        app_response = await _send_to_upstream(client, request, body, _APP_UPSTREAM)
        _app_reachable[0] = True
        return await _stream_response(app_response, client)
    except httpx2.HTTPError:
        if setup_response is not None:
            await setup_response.aclose()
        if request.url.path.startswith(_SETUP_ONLY_PREFIXES):
            await client.aclose()
            return _starting_response(request)
        if setup_fallback_selected:
            await client.aclose()
            return _starting_response(request)
        return await _send_to_app_and_latch(client, request, body)


@app.api_route(
    "/{path:path}",
    methods=["DELETE", "GET", "HEAD", "OPTIONS", "PATCH", "POST", "PUT"],
    response_model=None,
)
async def proxy(request: Request, path: str) -> StreamingResponse | HTMLResponse | JSONResponse:
    """Route setup traffic first and fall back to the normal app after handoff.

    Once `app` has returned any HTTP response in this process, the latch skips
    further `setup-web` calls (including `/setup/` paths) for the rest of the
    process lifetime, since setup completion is a one-way transition.
    """
    del path
    client = httpx2.AsyncClient(
        timeout=httpx2.Timeout(GatewayTimeoutSettings.PHASE_GATEWAY_REQUEST_TIMEOUT_SECONDS, read=None),
        follow_redirects=False,
    )

    if _app_reachable[0]:
        # The body is streamed and never held; the app's middleware enforces its cap.
        try:
            app_response = await _send_to_upstream(client, request, request.stream(), _APP_UPSTREAM)
        except httpx2.HTTPError:
            await client.aclose()
            return _starting_response(request)
        return await _stream_response(app_response, client)

    return await _proxy_before_latch(client, request)


__all__ = ["app", "proxy"]
