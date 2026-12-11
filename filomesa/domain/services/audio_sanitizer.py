"""Port for sanitizing uploaded or imported audio before persistence."""

from typing import Protocol

from filomesa.domain.services.media_storage import AudioProperties


class AudioSanitizerInterface(Protocol):
    """Remove unsafe metadata and report normalized audio properties."""

    async def sanitize(self, content_type: str, raw_data: bytes) -> tuple[bytes, str, str, AudioProperties | None]:
        """Return sanitized bytes, MIME type, extension, and optional duration."""
        ...  # pragma: no cover
