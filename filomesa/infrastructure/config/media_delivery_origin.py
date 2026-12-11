"""Derive the browser-facing origin of presigned media URLs from storage settings."""

from urllib.parse import urlsplit

_ALLOWED_SCHEMES = frozenset({"http", "https"})


def derive_media_delivery_origin(*, endpoint_url: str | None, bucket: str) -> str | None:
    """Return the origin a presigned object URL points to, or None when it cannot be determined.

    boto3 addresses objects path-style on an explicit endpoint, so the origin is the endpoint origin.
    Without an endpoint, boto3's default client signs against the virtual-hosted global S3 host
    regardless of region; this relies on that default behavior.
    """
    if endpoint_url is None:
        return f"https://{bucket}.s3.amazonaws.com"

    try:
        parts = urlsplit(endpoint_url)
        host = parts.hostname
        port = parts.port
    except ValueError:
        return None
    if parts.scheme not in _ALLOWED_SCHEMES or not host:
        return None
    return f"{parts.scheme}://{host}" if port is None else f"{parts.scheme}://{host}:{port}"
