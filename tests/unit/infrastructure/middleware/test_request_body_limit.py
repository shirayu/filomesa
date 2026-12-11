"""Request body cap enforced while the ASGI body is received."""

import asyncio
import json
from collections.abc import AsyncIterator
from typing import Any

import httpx2 as httpx
import pytest
from fastapi import FastAPI, File, HTTPException, UploadFile
from starlette.datastructures import UploadFile as StarletteUploadFile
from starlette.types import Message, Receive, Scope, Send

from filomesa.domain.errors.codes import MediaErrorCode
from filomesa.infrastructure.middleware.request_body_limit import RequestBodyLimitMiddleware
from filomesa.infrastructure.server.exceptions import add_exception_handlers

CAP = 1000


def _scope(headers: list[tuple[bytes, bytes]] | None = None) -> Scope:
    return {
        "type": "http",
        "method": "POST",
        "path": "/upload",
        "headers": headers or [],
        "query_string": b"",
        "scheme": "http",
        "server": ("test", 80),
        "client": ("test", 1),
        "http_version": "1.1",
        "state": {},
    }


class _Harness:
    """Direct ASGI driver that counts receive calls and bytes forwarded to the app."""

    def __init__(self, chunks: list[bytes], *, cap: int = CAP) -> None:
        self.chunks = list(chunks)
        self.cap = cap
        self.sent: list[Message] = []
        self.server_receive_calls = 0
        self.forwarded_bytes = 0
        self.app_error: BaseException | None = None

    async def _server_receive(self) -> Message:
        self.server_receive_calls += 1
        if self.chunks:
            chunk = self.chunks.pop(0)
            return {"type": "http.request", "body": chunk, "more_body": bool(self.chunks)}
        return {"type": "http.disconnect"}

    async def _send(self, message: Message) -> None:
        self.sent.append(message)

    async def run(self, headers: list[tuple[bytes, bytes]] | None = None) -> None:
        async def app(scope: Scope, receive: Receive, send: Send) -> None:
            try:
                while True:
                    message = await receive()
                    if message["type"] != "http.request":
                        break
                    self.forwarded_bytes += len(message.get("body", b""))
                    if not message.get("more_body", False):
                        break
            except BaseException as exc:
                self.app_error = exc
                raise
            await send({"type": "http.response.start", "status": 204, "headers": []})
            await send({"type": "http.response.body", "body": b""})

        middleware = RequestBodyLimitMiddleware(app, limit_bytes=lambda _scope: self.cap)
        await middleware(_scope(headers), self._server_receive, self._send)

    @property
    def starts(self) -> list[Message]:
        return [m for m in self.sent if m["type"] == "http.response.start"]

    @property
    def body(self) -> bytes:
        return b"".join(m.get("body", b"") for m in self.sent if m["type"] == "http.response.body")


def _cl(value: int) -> list[tuple[bytes, bytes]]:
    return [(b"content-length", str(value).encode())]


@pytest.mark.asyncio
async def test_body_exactly_at_cap_is_forwarded() -> None:
    harness = _Harness([b"a" * 400, b"b" * 600])
    await harness.run(_cl(CAP))
    assert harness.starts[0]["status"] == 204
    assert harness.forwarded_bytes == 1000


@pytest.mark.asyncio
async def test_declared_oversized_content_length_rejected_without_receiving() -> None:
    harness = _Harness([b"a" * 10])
    await harness.run(_cl(CAP + 1))
    assert [m["status"] for m in harness.starts] == [413]
    assert harness.server_receive_calls == 0
    assert harness.forwarded_bytes == 0
    payload = json.loads(harness.body)
    assert payload["error_code"] == MediaErrorCode.FILE_TOO_LARGE.value


@pytest.mark.asyncio
async def test_missing_content_length_over_cap_is_rejected_once_and_not_forwarded() -> None:
    harness = _Harness([b"a" * 600, b"b" * 401, b"c" * 5000])
    await harness.run()
    assert [m["status"] for m in harness.starts] == [413]
    assert harness.forwarded_bytes == 600  # the crossing chunk is not forwarded
    assert harness.server_receive_calls == 2  # nothing is read past the crossing chunk


@pytest.mark.asyncio
async def test_missing_content_length_at_cap_succeeds() -> None:
    harness = _Harness([b"a" * 600, b"b" * 400])
    await harness.run()
    assert harness.starts[0]["status"] == 204
    assert harness.forwarded_bytes == 1000


@pytest.mark.asyncio
async def test_understated_content_length_across_chunks_is_rejected() -> None:
    harness = _Harness([b"a" * 300, b"b" * 300, b"c" * 401])
    await harness.run(_cl(10))
    assert [m["status"] for m in harness.starts] == [413]
    assert harness.forwarded_bytes == 600


@pytest.mark.asyncio
async def test_canonical_413_is_single_even_if_app_swallows_the_abort() -> None:
    harness = _Harness([b"a" * 2000])
    sent: list[Message] = []

    async def swallowing_app(scope: Scope, receive: Receive, send: Send) -> None:
        try:
            await receive()
        except Exception:
            pass

    middleware = RequestBodyLimitMiddleware(swallowing_app, limit_bytes=lambda _scope: CAP)

    async def record(message: Message) -> None:
        sent.append(message)

    await middleware(_scope(), harness._server_receive, record)
    assert [m["status"] for m in sent if m["type"] == "http.response.start"] == [413]


async def _unused_receive() -> Message:
    raise AssertionError("receive must not be called")


async def _unused_send(message: Message) -> None:
    raise AssertionError("send must not be called")


@pytest.mark.asyncio
async def test_non_http_scope_passes_through() -> None:
    called: list[str] = []

    async def app(scope: Scope, receive: Receive, send: Send) -> None:
        called.append(scope["type"])

    middleware = RequestBodyLimitMiddleware(app, limit_bytes=lambda _scope: CAP)
    await middleware({"type": "lifespan"}, _unused_receive, _unused_send)
    assert called == ["lifespan"]


@pytest.fixture
def opened_uploads(monkeypatch: pytest.MonkeyPatch) -> list[StarletteUploadFile]:
    """Record every UploadFile the real multipart parser creates."""
    opened: list[StarletteUploadFile] = []
    original_init = StarletteUploadFile.__init__

    def tracking_init(self: StarletteUploadFile, *args: Any, **kwargs: Any) -> None:
        original_init(self, *args, **kwargs)
        opened.append(self)

    monkeypatch.setattr(StarletteUploadFile, "__init__", tracking_init)
    return opened


def _multipart_app(cap: int, read_sizes: list[int]) -> FastAPI:
    app = FastAPI()
    add_exception_handlers(app)

    @app.post("/upload")
    async def upload(file: UploadFile = File(...)) -> dict[str, int]:
        read_sizes.append(len(await file.read()))
        return {"size": read_sizes[-1]}

    app.add_middleware(RequestBodyLimitMiddleware, limit_bytes=lambda _scope: cap)
    return app


async def _post_chunked(app: FastAPI, chunks: list[bytes], boundary: str) -> httpx.Response:
    async def body() -> AsyncIterator[bytes]:
        for chunk in chunks:
            yield chunk

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        return await client.post(
            "/upload",
            content=body(),
            headers={"content-type": f"multipart/form-data; boundary={boundary}"},
        )


def _part_head(boundary: str) -> bytes:
    return (
        f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="a.bin"\r\n'
        "Content-Type: application/octet-stream\r\n\r\n"
    ).encode()


@pytest.mark.asyncio
async def test_real_multipart_abort_closes_spooled_files(opened_uploads: list[StarletteUploadFile]) -> None:
    opened = opened_uploads
    read_sizes: list[int] = []
    app = _multipart_app(5000, read_sizes)
    boundary = "XBOUNDARY"
    chunks = [_part_head(boundary), b"x" * 3000, b"y" * 3000, b"z" * 3000]  # spooling starts, then overflows

    response = await _post_chunked(app, chunks, boundary)

    assert response.status_code == 413
    assert response.json()["error_code"] == MediaErrorCode.FILE_TOO_LARGE.value
    assert opened, "multipart parser should have started spooling a file"
    assert all(f.file.closed for f in opened)
    assert read_sizes == []  # the endpoint never ran


@pytest.mark.asyncio
async def test_real_multipart_within_cap_succeeds() -> None:
    read_sizes: list[int] = []
    app = _multipart_app(5000, read_sizes)
    boundary = "XBOUNDARY"
    chunks = [_part_head(boundary), b"x" * 3000, f"\r\n--{boundary}--\r\n".encode()]

    response = await _post_chunked(app, chunks, boundary)

    assert response.status_code == 200
    assert read_sizes == [3000]


@pytest.mark.asyncio
async def test_client_cancellation_after_spooling_started_closes_files(
    opened_uploads: list[StarletteUploadFile],
) -> None:
    opened = opened_uploads
    read_sizes: list[int] = []
    app = _multipart_app(50_000, read_sizes)
    boundary = "XBOUNDARY"
    first_chunks_sent = asyncio.Event()
    messages: list[Message] = []

    async def receive() -> Message:
        if not messages:
            messages.append({})
            return {"type": "http.request", "body": _part_head(boundary) + b"x" * 100, "more_body": True}
        first_chunks_sent.set()
        await asyncio.Event().wait()  # client stalls forever; the task is cancelled
        raise AssertionError("unreachable")

    async def send(message: Message) -> None:
        return None

    scope = _scope([(b"content-type", f"multipart/form-data; boundary={boundary}".encode())])
    task = asyncio.create_task(app(scope, receive, send))
    await first_chunks_sent.wait()
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task

    assert opened
    assert all(f.file.closed for f in opened)
    assert read_sizes == []


@pytest.mark.asyncio
async def test_receive_after_abort_raises_again_without_reading_the_server() -> None:
    harness = _Harness([b"a" * 2000])
    second_call_status: list[int] = []

    async def retrying_app(scope: Scope, receive: Receive, send: Send) -> None:
        with pytest.raises(HTTPException) as first:
            await receive()
        with pytest.raises(HTTPException) as second:
            await receive()
        second_call_status.append(second.value.status_code)
        assert first.value.status_code == second.value.status_code

    middleware = RequestBodyLimitMiddleware(retrying_app, limit_bytes=lambda _scope: CAP)
    await middleware(_scope(), harness._server_receive, harness._send)

    assert second_call_status == [413]
    assert harness.server_receive_calls == 1


@pytest.mark.asyncio
async def test_non_request_messages_are_forwarded_and_not_counted() -> None:
    harness = _Harness([])
    received: list[str] = []

    async def app(scope: Scope, receive: Receive, send: Send) -> None:
        received.append((await receive())["type"])

    middleware = RequestBodyLimitMiddleware(app, limit_bytes=lambda _scope: 0)
    await middleware(_scope(), harness._server_receive, harness._send)

    assert received == ["http.disconnect"]
    assert harness.sent == []


@pytest.mark.asyncio
async def test_http_exception_unrelated_to_the_cap_propagates() -> None:
    harness = _Harness([b"a" * 10])

    async def failing_app(scope: Scope, receive: Receive, send: Send) -> None:
        raise HTTPException(status_code=418)

    middleware = RequestBodyLimitMiddleware(failing_app, limit_bytes=lambda _scope: CAP)

    with pytest.raises(HTTPException) as caught:
        await middleware(_scope(), harness._server_receive, harness._send)
    assert caught.value.status_code == 418
    assert harness.sent == []


@pytest.mark.asyncio
async def test_malformed_content_length_falls_back_to_counting_received_bytes() -> None:
    harness = _Harness([b"a" * 2000])
    await harness.run([(b"content-length", b"not-a-number")])
    assert [m["status"] for m in harness.starts] == [413]
    assert harness.forwarded_bytes == 0


@pytest.mark.asyncio
async def test_other_headers_before_content_length_are_skipped() -> None:
    harness = _Harness([b"a" * 10])
    await harness.run([(b"x-other", b"1"), *_cl(CAP + 1)])
    assert [m["status"] for m in harness.starts] == [413]
    assert harness.server_receive_calls == 0
