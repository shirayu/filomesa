"""URL helpers for E2E diagnostics."""

from __future__ import annotations

from urllib.parse import SplitResult, urlsplit, urlunsplit


def safe_endpoint(value: str) -> str:
    """Remove URL userinfo, query, and fragment while preserving the endpoint."""
    try:
        parsed = urlsplit(value)
    except ValueError:
        return value.partition("?")[0].partition("#")[0]
    if parsed.scheme.lower() not in {"http", "https"} or not parsed.netloc:
        return value.partition("?")[0].partition("#")[0]
    try:
        hostname = parsed.hostname
        port = parsed.port
    except ValueError:
        return value.partition("?")[0].partition("#")[0]
    if not hostname:
        return value.partition("?")[0].partition("#")[0]
    host = f"[{hostname}]" if ":" in hostname and not hostname.startswith("[") else hostname
    netloc = host if port is None else f"{host}:{port}"
    sanitized = SplitResult(parsed.scheme, netloc, parsed.path, "", "")
    return urlunsplit(sanitized)
