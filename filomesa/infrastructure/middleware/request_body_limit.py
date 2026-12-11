"""Pure ASGI cap on the request body the application will receive."""

from collections.abc import Callable

from fastapi import HTTPException
from starlette.requests import Request
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from filomesa.domain.errors.codes import MediaErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.infrastructure.error_handlers import ErrorHandler
from filomesa.infrastructure.server.exceptions import build_app_exception_response

BodyLimitProvider = Callable[[Scope], int]

_BODY_TOO_LARGE_MESSAGE = "The request body exceeds the size limit"


class _LimitedReceive:
    """Receive wrapper that counts body bytes and aborts at the cap without forwarding the crossing chunk."""

    def __init__(self, receive: Receive, scope: Scope, limit_bytes: BodyLimitProvider) -> None:
        self._receive = receive
        self._scope = scope
        self._limit_bytes = limit_bytes
        self._received = 0
        self.exceeded = False

    async def __call__(self) -> Message:
        if self.exceeded:
            raise _body_too_large_http_exception()
        message = await self._receive()
        if message["type"] == "http.request":
            self._received += len(message.get("body", b""))
            if self._received > self._limit_bytes(self._scope):
                self.exceeded = True
                raise _body_too_large_http_exception()
        return message


class _StartedResponseTracker:
    """Send wrapper that remembers whether the application began a response."""

    def __init__(self, send: Send) -> None:
        self._send = send
        self.started = False

    async def __call__(self, message: Message) -> None:
        if message["type"] == "http.response.start":
            self.started = True
        await self._send(message)


class RequestBodyLimitMiddleware:
    """Reject oversized bodies by Content-Length or by counting received bytes.

    The abort is an HTTPException because FastAPI re-raises it from body parsing,
    while any other exception there would be rewritten to a generic 400.
    The cap is resolved per request so runtime settings changes take effect.
    The crossing chunk is never forwarded; the abort travels through the
    application's own receive path so the multipart parser closes its files.
    """

    def __init__(self, app: ASGIApp, *, limit_bytes: BodyLimitProvider) -> None:
        self.app = app
        self._limit_bytes = limit_bytes

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        declared = _declared_content_length(scope)
        if declared is not None and declared > self._limit_bytes(scope):
            await self._reject(scope, receive, send)
            return

        limited_receive = _LimitedReceive(receive, scope, self._limit_bytes)
        tracked_send = _StartedResponseTracker(send)
        try:
            await self.app(scope, limited_receive, tracked_send)
        except HTTPException:
            if not limited_receive.exceeded:
                raise
        if limited_receive.exceeded and not tracked_send.started:
            await self._reject(scope, receive, send)

    @staticmethod
    async def _reject(scope: Scope, receive: Receive, send: Send) -> None:
        request = Request(scope, receive)
        response = build_app_exception_response(request, _body_too_large_error())
        response.headers["Connection"] = "close"
        await response(scope, receive, send)


def _body_too_large_http_exception() -> HTTPException:
    return ErrorHandler.to_http_exception(_body_too_large_error())


def _body_too_large_error() -> AppException:
    return AppException(MediaErrorCode.FILE_TOO_LARGE, _BODY_TOO_LARGE_MESSAGE)


def _declared_content_length(scope: Scope) -> int | None:
    for name, value in scope["headers"]:
        if name == b"content-length":
            try:
                return int(value)
            except ValueError:
                return None
    return None
