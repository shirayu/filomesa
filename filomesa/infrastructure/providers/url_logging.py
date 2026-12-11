"""Safe provider URL representations for operational logs."""

from urllib.parse import urlsplit, urlunsplit


def safe_url_for_logging(url: str) -> str:
    """Return only the scheme, host, port, and path from a provider URL."""
    try:
        parsed = urlsplit(url)
        hostname = parsed.hostname
        port = parsed.port
    except ValueError:
        return "<invalid-url>"
    if hostname is None:
        return "<invalid-url>"

    host = f"[{hostname}]" if ":" in hostname else hostname
    netloc = f"{host}:{port}" if port is not None else host
    return urlunsplit((parsed.scheme, netloc, parsed.path, "", ""))
