"""Provider endpoint URL value rules."""

import ipaddress
import socket
from enum import StrEnum
from typing import Final
from urllib.parse import urlsplit

_ALLOWED_SCHEMES: Final[frozenset[str]] = frozenset({"http", "https"})
_BLOCKED_HOSTNAMES: Final[frozenset[str]] = frozenset({"metadata.google.internal"})
_BLOCKED_IPV4_NETWORKS: Final[tuple[ipaddress.IPv4Network, ...]] = (ipaddress.IPv4Network("169.254.0.0/16"),)
_BLOCKED_IPV6_ADDRESSES: Final[frozenset[ipaddress.IPv6Address]] = frozenset({ipaddress.IPv6Address("fd00:ec2::254")})


class ProviderUrlViolation(StrEnum):
    """Reasons a provider URL is rejected; values are user-facing messages."""

    MALFORMED = "provider URLs must be valid absolute HTTP(S) URLs"
    UNSAFE_COMPONENT = "provider URLs must not contain userinfo, query, or fragment"
    METADATA_DESTINATION = "provider URLs must not target cloud metadata endpoints"


def _parse_ipv4_like(hostname: str) -> ipaddress.IPv4Address | None:
    """Resolve numeric host spellings (decimal, octal, hex, short forms) the way the OS does."""
    try:
        return ipaddress.IPv4Address(socket.inet_aton(hostname))
    except OSError:
        return None


def _canonical_hostname(hostname: str) -> str | None:
    """Fold host spellings to the ASCII form the HTTP client connects to.

    The IDNA codec maps Unicode dots and compatibility characters to ASCII; None means unencodable.
    """
    try:
        ascii_host = hostname.encode("idna").decode("ascii")
    except UnicodeError:
        return None
    return ascii_host.lower().rstrip(".")


def _is_metadata_destination(hostname: str) -> bool:
    ipv6: ipaddress.IPv6Address | None
    try:
        ipv6 = ipaddress.IPv6Address(hostname.partition("%")[0])
    except ValueError:
        ipv6 = None
    if ipv6 is not None:
        if ipv6 in _BLOCKED_IPV6_ADDRESSES:
            return True
        embedded = ipv6.ipv4_mapped
        return embedded is not None and any(embedded in network for network in _BLOCKED_IPV4_NETWORKS)

    ipv4 = _parse_ipv4_like(hostname)
    if ipv4 is not None:
        return any(ipv4 in network for network in _BLOCKED_IPV4_NETWORKS)
    return hostname in _BLOCKED_HOSTNAMES


def find_provider_url_violation(value: str) -> ProviderUrlViolation | None:
    """Return why a provider URL is rejected, or None when it is acceptable.

    Only plain HTTP(S) URLs that do not target cloud metadata endpoints are acceptable.
    The check is static: hostnames are not resolved.
    """
    parsed = urlsplit(value)
    try:
        hostname = parsed.hostname
        port = parsed.port
    except ValueError:
        return ProviderUrlViolation.MALFORMED
    if parsed.scheme not in _ALLOWED_SCHEMES or hostname is None or (port is not None and not 0 <= port <= 65535):
        return ProviderUrlViolation.MALFORMED
    if parsed.username is not None or parsed.password is not None or parsed.query or parsed.fragment:
        return ProviderUrlViolation.UNSAFE_COMPONENT
    canonical = _canonical_hostname(hostname)
    if canonical is None:
        return ProviderUrlViolation.MALFORMED
    if _is_metadata_destination(canonical):
        return ProviderUrlViolation.METADATA_DESTINATION
    return None
