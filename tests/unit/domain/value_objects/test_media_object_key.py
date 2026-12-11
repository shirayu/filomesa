"""Contract tests for media object key semantic types."""

from __future__ import annotations

import pytest
from pydantic import TypeAdapter, ValidationError

from filomesa.domain.value_objects.media_object_key import MediaObjectKey, MediaObjectPrefix


@pytest.mark.parametrize(
    "value",
    [
        "objects/avatar.png",
        "media/123/pending/vision/456/456.original.jpg",
        "media/123/messages/456/789/789.resized.png",
        "media/123/generated/456/789/789.original.webp",
        "folder/file name.txt",
    ],
)
def test_media_object_key_accepts_safe_relative_keys(value: str) -> None:
    """Safe relative object keys round-trip without normalization."""
    media_object_key = MediaObjectKey.parse(value)

    assert media_object_key.value == value
    assert media_object_key.to_wire_value() == value


@pytest.mark.parametrize(
    "value",
    [
        "",
        "/media/user/avatar.png",
        "media/user/avatar.png/",
        "media//user/avatar.png",
        "media/./user/avatar.png",
        "media/../user/avatar.png",
        "media/user/./avatar.png",
        "media/user/../avatar.png",
        "media\\user\\avatar.png",
        " media/user/avatar.png",
        "media/user/avatar.png ",
        "media/user/avatar\n.png",
        "media/user/avatar\x00.png",
        "media/user/avatar\u007f.png",
        "media/user/avatar\u200b.png",
        "media/user/avatar\ufeff.png",
        "media/user/\U0001f600.png",
    ],
)
def test_media_object_key_rejects_unsafe_or_ambiguous_values(value: str) -> None:
    """Object keys reject traversal, separators, and non-printing text."""
    with pytest.raises(ValidationError):
        MediaObjectKey.parse(value)


@pytest.mark.parametrize(
    "value",
    [
        "media/",
        "media/user/",
        "media/user/messages/123/",
        "objects/archive/",
    ],
)
def test_media_object_prefix_accepts_safe_canonical_prefixes(value: str) -> None:
    """Canonical prefixes end in one slash and round-trip unchanged."""
    media_object_prefix = MediaObjectPrefix.parse(value)

    assert media_object_prefix.value == value
    assert media_object_prefix.to_wire_value() == value


@pytest.mark.parametrize(
    "value",
    [
        "",
        "/",
        "media",
        "media//",
        "media/../",
        "media\\user\\",
        " media/user/",
        "media/user/ ",
        "media/user/\u200b/",
    ],
)
def test_media_object_prefix_rejects_noncanonical_values(value: str) -> None:
    """Prefixes reject root sentinels, traversal, and missing delimiters."""
    with pytest.raises(ValidationError):
        MediaObjectPrefix.parse(value)


@pytest.mark.parametrize(
    ("semantic_type", "value"),
    [
        (MediaObjectKey, "media/user/avatar.png"),
        (MediaObjectPrefix, "media/user/"),
    ],
)
def test_media_path_values_reject_implicit_string_conversion(
    semantic_type: type[MediaObjectKey] | type[MediaObjectPrefix], value: str
) -> None:
    """Wire serialization is explicit for both semantic types."""
    semantic_value = semantic_type.parse(value)

    with pytest.raises(TypeError, match="to_wire_value"):
        str(semantic_value)


def test_media_object_key_parse_is_idempotent() -> None:
    """Parsing an already-parsed MediaObjectKey returns the same instance."""
    key = MediaObjectKey.parse("media/user/avatar.png")
    reparsed = MediaObjectKey.parse(key)

    assert reparsed is key


def test_media_object_key_construction_is_idempotent() -> None:
    """Constructing MediaObjectKey from an existing instance returns the same instance."""
    key = MediaObjectKey.parse("media/user/avatar.png")
    reconstructed = MediaObjectKey(key)

    assert reconstructed is key


def test_media_object_prefix_parse_is_idempotent() -> None:
    """Parsing an already-parsed MediaObjectPrefix returns the same instance."""
    prefix = MediaObjectPrefix.parse("media/user/")
    reparsed = MediaObjectPrefix.parse(prefix)

    assert reparsed is prefix


def test_media_object_prefix_construction_is_idempotent() -> None:
    """Constructing MediaObjectPrefix from an existing instance returns the same instance."""
    prefix = MediaObjectPrefix.parse("media/user/")
    reconstructed = MediaObjectPrefix(prefix)

    assert reconstructed is prefix


@pytest.mark.parametrize(
    ("semantic_type", "value"),
    [
        (MediaObjectKey, "media/user/avatar.png"),
        (MediaObjectPrefix, "media/user/"),
    ],
)
def test_media_path_values_keep_a_string_json_contract(
    semantic_type: type[MediaObjectKey] | type[MediaObjectPrefix], value: str
) -> None:
    """Pydantic validation and JSON serialization retain the string contract."""
    adapter = TypeAdapter(semantic_type)
    semantic_value = adapter.validate_python(value)

    assert adapter.dump_python(semantic_value, mode="json") == value
    assert adapter.json_schema()["type"] == "string"
