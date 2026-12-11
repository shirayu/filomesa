"""Tests for identifier value object helpers."""

import uuid

import pytest

from filomesa.domain.value_objects.identifiers import (
    format_byte_size,
    generate_message_id,
    generate_session_id,
)


def test_generate_session_id_returns_uuid() -> None:
    """Session ID generator returns UUID7 values for time-ordering."""
    session_id = generate_session_id()
    assert isinstance(session_id, uuid.UUID)
    assert session_id.version == 7


def test_generate_message_id_returns_uuid7() -> None:
    """Message IDs use UUID7 for ordering."""
    message_id = generate_message_id()
    assert isinstance(message_id, uuid.UUID)
    assert message_id.version == 7


@pytest.mark.parametrize(
    ("size", "expected"),
    [
        (0, "0 B"),
        (1, "1.0 B"),
        (1023, "1023.0 B"),
        (1024, "1.0 KiB"),
        (1024 * 1024 - 1, "1024.0 KiB"),
        (1024 * 1024, "1.0 MiB"),
        (1024**3, "1.0 GiB"),
        (1024**4, "1024.0 GiB"),
    ],
)
def test_format_byte_size_converts_using_base_1024(size: int, expected: str) -> None:
    """Byte sizes convert to human-readable units on base-1024 boundaries."""
    assert format_byte_size(size) == expected
