"""Domain service for deriving privacy-preserving session device labels."""

from typing import Final

_BROWSER_PATTERNS: Final[tuple[tuple[str, str], ...]] = (
    ("edg/", "Edge"),
    ("chrome/", "Chrome"),
    ("firefox/", "Firefox"),
    ("safari/", "Safari"),
)
_OS_PATTERNS: Final[tuple[tuple[tuple[str, ...], str], ...]] = (
    (("windows nt",), "Windows"),
    (("mac os x",), "macOS"),
    (("android",), "Android"),
    (("iphone", "ipad"), "iOS"),
    (("linux",), "Linux"),
)


class AuthSessionDeviceInfoDomainService:
    """Derive a stable browser/OS label without retaining the raw User-Agent."""

    @staticmethod
    def derive_device_label(user_agent: str | None) -> str | None:
        """Return the contract label for a User-Agent header value."""
        if not user_agent:
            return None

        normalized = user_agent.casefold()
        browser = next(
            (label for pattern, label in _BROWSER_PATTERNS if pattern in normalized),
            "Unknown",
        )
        operating_system = next(
            (label for patterns, label in _OS_PATTERNS if any(pattern in normalized for pattern in patterns)),
            "Unknown",
        )
        return f"{browser} on {operating_system}"
