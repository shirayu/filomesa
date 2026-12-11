"""Same-origin enforcement for the pre-authentication setup completion request."""

from __future__ import annotations

from urllib.parse import urlsplit

from fastapi import Request

from filomesa.domain.errors.codes import SetupErrorCode
from filomesa.domain.errors.exceptions import AppException


def _origin_matches_request(origin_or_referer: str, request: Request) -> bool:
    parsed = urlsplit(origin_or_referer)
    if not parsed.scheme or not parsed.netloc:
        return False
    return parsed.scheme == request.url.scheme and parsed.netloc == request.url.netloc


async def verify_setup_same_origin(request: Request) -> None:
    """Reject any completion request whose Origin/Referer does not match this host.

    The setup flow has no session cookie to anchor CSRF verification against,
    so same-origin is enforced directly from browser-supplied headers instead.
    """
    origin = request.headers.get("origin")
    candidate = origin or request.headers.get("referer")
    if not candidate or not _origin_matches_request(candidate, request):
        raise AppException(SetupErrorCode.REQUEST_ORIGIN_REJECTED, "Setup completion requires a same-origin request")


__all__ = ["verify_setup_same_origin"]
