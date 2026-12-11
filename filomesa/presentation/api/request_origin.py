"""Trusted-origin admission for browser cookie-backed requests."""

from __future__ import annotations

from collections.abc import Iterable
from urllib.parse import urlsplit

from fastapi import Request

_DEFAULT_PORTS = {"http": 80, "https": 443}


def normalize_origin(value: str, *, allow_path: bool = False) -> str | None:
    """Return ``scheme://host[:port]`` with lowercase scheme/host and default port removed.

    Returns ``None`` for null, wildcard, malformed, or non-http(s) values. Origin values must not
    carry a path; Referer values (``allow_path=True``) may.
    """
    try:
        parts = urlsplit(value.strip())
        scheme = parts.scheme.lower()
        hostname = parts.hostname
        port = parts.port
    except ValueError:
        return None
    if scheme not in _DEFAULT_PORTS or not hostname or parts.username is not None or parts.password is not None:
        return None
    if not allow_path and (parts.path not in ("", "/") or parts.query or parts.fragment):
        return None
    host = f"[{hostname}]" if ":" in hostname else hostname
    if port is None or port == _DEFAULT_PORTS[scheme]:
        return f"{scheme}://{host}"
    return f"{scheme}://{host}:{port}"


def effective_application_origin(request: Request) -> str | None:
    """Origin built from the ASGI scheme (after trusted-proxy handling) and the preserved public Host."""
    host = request.headers.get("host")
    if not host:
        return None
    return normalize_origin(f"{request.url.scheme}://{host}")


def is_trusted_origin_request(request: Request, configured_origins: Iterable[str]) -> bool:
    """Apply the Origin-then-Referer admission table to one request."""
    trusted = {normalized for item in configured_origins if (normalized := normalize_origin(item)) is not None}
    effective = effective_application_origin(request)
    if effective is not None:
        trusted.add(effective)

    origin = request.headers.get("origin")
    if origin is not None:
        normalized_origin = normalize_origin(origin)
        return normalized_origin is not None and normalized_origin in trusted

    referer = request.headers.get("referer")
    if referer is None:
        return False
    normalized_referer = normalize_origin(referer, allow_path=True)
    return normalized_referer is not None and normalized_referer in trusted
