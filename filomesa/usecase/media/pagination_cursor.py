"""Shared offset-cursor decoding for Media list use cases."""

from __future__ import annotations

from filomesa.domain.errors.codes import ValidationErrorCode
from filomesa.domain.errors.exceptions import AppException

_OFFSET_CURSOR_PREFIX = "offset:"


def decode_offset_cursor(cursor: str | None) -> int:
    """Decode a Media list cursor into a validated non-negative offset.

    Raises AppException(ValidationErrorCode.FIELD_INVALID) for a cursor that
    is not a non-negative integer, instead of silently falling back to page 0.
    """
    if cursor is None:
        return 0
    raw = cursor.removeprefix(_OFFSET_CURSOR_PREFIX)
    try:
        offset = int(raw)
    except ValueError as exc:
        raise AppException(ValidationErrorCode.FIELD_INVALID, "Media cursor must be a valid offset") from exc
    if offset < 0:
        raise AppException(ValidationErrorCode.FIELD_INVALID, "Media cursor must not be negative")
    return offset


def encode_offset_cursor(offset: int) -> str:
    """Encode a validated non-negative offset into an opaque Media list cursor."""
    return f"{_OFFSET_CURSOR_PREFIX}{offset}"
