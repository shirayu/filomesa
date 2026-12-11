"""Tests for ModelIdentifier value object."""

import pytest
from pydantic import ValidationError

from filomesa.domain.value_objects.model_identifier import INTERNAL_DEFAULT_PROVIDER_ID, ModelIdentifier
from filomesa.domain.value_objects.model_identity import build_model_annotation_key, build_model_match_key


def test_parse_with_provider_and_model() -> None:
    """ModelIdentifier.parse should split provider/model format."""
    identifier = ModelIdentifier.parse("openai/gpt-4o")

    assert identifier.provider_id == "openai"
    assert identifier.provider_model_id == "gpt-4o"
    assert identifier.is_default_provider() is False
    assert identifier.to_wire_value() == "openai/gpt-4o"


def test_parse_without_provider_uses_default() -> None:
    """ModelIdentifier.parse should use default provider when no prefix is present."""
    identifier = ModelIdentifier.parse("gpt-4o")

    assert identifier.provider_id == INTERNAL_DEFAULT_PROVIDER_ID
    assert identifier.provider_model_id == "gpt-4o"
    assert identifier.is_default_provider() is True
    assert identifier.to_wire_value() == "gpt-4o"


def test_parse_allows_nested_model_path() -> None:
    """ModelIdentifier.parse should keep extra path segments in model name."""
    identifier = ModelIdentifier.parse("openai/gpt-4o/mini")

    assert identifier.provider_id == "openai"
    assert identifier.provider_model_id == "gpt-4o/mini"
    assert identifier.to_wire_value() == "openai/gpt-4o/mini"


@pytest.mark.parametrize(
    ("value", "provider_id", "provider_model_id", "wire_value"),
    [
        ("gpt-4o", INTERNAL_DEFAULT_PROVIDER_ID, "gpt-4o", "gpt-4o"),
        ("openai/gpt-4o", "openai", "gpt-4o", "openai/gpt-4o"),
        ("openai/owner/model", "openai", "owner/model", "openai/owner/model"),
        ("ollama/model:tag", "ollama", "model:tag", "ollama/model:tag"),
        ("openai/default/model", "openai", "default/model", "openai/default/model"),
    ],
)
def test_new_contract_parse_and_round_trip(
    value: str,
    provider_id: str,
    provider_model_id: str,
    wire_value: str,
) -> None:
    """The new parser preserves valid opaque provider-local model IDs."""
    identifier = ModelIdentifier.parse(value)

    assert identifier.provider_id == provider_id
    assert identifier.provider_model_id == provider_model_id
    assert identifier.to_wire_value() == wire_value


@pytest.mark.parametrize(
    "value",
    [
        "",
        "/model",
        "provider/",
        " model",
        "model ",
        " provider/model",
        "provider/model ",
        "provider/\nmodel",
        "pro\tvider/model",
        "__default__",
        "__default__/model",
        "default/model",
    ],
)
def test_new_contract_rejects_invalid_external_values(value: str) -> None:
    """The new parser rejects ambiguous, reserved, or unsafe values."""
    with pytest.raises(ValidationError):
        ModelIdentifier.parse(value)


def test_new_contract_factory_preserves_nested_provider_model_id() -> None:
    """The provider factory does not parse slashes in a local model ID."""
    identifier = ModelIdentifier.from_provider_model_id("openai", "owner/model:tag")

    assert identifier.provider_id == "openai"
    assert identifier.provider_model_id == "owner/model:tag"
    assert identifier.to_wire_value() == "openai/owner/model:tag"


def test_new_contract_rejects_implicit_string_conversion() -> None:
    """Wire serialization must be explicit."""
    identifier = ModelIdentifier.parse("openai/gpt-4o")

    with pytest.raises(TypeError, match="to_wire_value"):
        str(identifier)


@pytest.mark.parametrize(
    "data",
    [
        {"provider_id": "", "provider_model_id": "model"},
        {"provider_id": "provider", "provider_model_id": ""},
        {"provider_id": " provider", "provider_model_id": "model"},
        {"provider_id": "provider", "provider_model_id": "model "},
        {"provider_id": "pro\nvider", "provider_model_id": "model"},
        {"provider_id": "provider", "provider_model_id": "mod\tel"},
        {"provider_id": "default", "provider_model_id": "model"},
        {"provider_id": "provider/name", "provider_model_id": "model"},
        {"provider_id": INTERNAL_DEFAULT_PROVIDER_ID, "provider_model_id": INTERNAL_DEFAULT_PROVIDER_ID},
    ],
)
def test_direct_constructor_enforces_invariants(data: dict[str, str]) -> None:
    """Direct construction cannot bypass field invariants."""
    with pytest.raises(ValidationError):
        ModelIdentifier(**data)


def test_direct_constructor_allows_internal_default_provider() -> None:
    """The internal sentinel remains available for domain construction."""
    identifier = ModelIdentifier(
        provider_id=INTERNAL_DEFAULT_PROVIDER_ID,
        provider_model_id="gpt-4o",
    )

    assert identifier.is_default_provider()
    assert identifier.to_wire_value() == "gpt-4o"


def test_segment_validator_rejects_empty_segment() -> None:
    """The shared segment validator rejects empty strings before provider-specific checks."""
    with pytest.raises(ValueError, match="must not be empty"):
        ModelIdentifier.validate_segment("")


@pytest.mark.parametrize("provider_id", [INTERNAL_DEFAULT_PROVIDER_ID, "default"])
def test_factory_rejects_reserved_provider_ids(provider_id: str) -> None:
    """Explicit provider factories cannot expose reserved provider IDs."""
    with pytest.raises(ValidationError):
        ModelIdentifier.from_provider_model_id(provider_id, "gpt-4o")


def test_model_match_key_uses_fallback_stem_for_symbol_only_model_id() -> None:
    """Model identity normalization should keep keys valid when the stem becomes empty."""
    assert build_model_match_key("provider/!!!") == "mm1:model"


@pytest.mark.parametrize(
    ("wire_model_id", "expected_match_key"),
    [
        ("openai/gpt-4o", "mm1:gpt-4o"),
        ("provider/a:b/c", "mm1:a-b-c"),
        ("provider/a...b", "mm1:a-b"),
        ("provider/!!!", "mm1:model"),
    ],
)
def test_model_match_key_normalization_has_stable_expected_values(wire_model_id: str, expected_match_key: str) -> None:
    assert build_model_match_key(wire_model_id) == expected_match_key


def test_model_annotation_key_keeps_normalized_stem_and_digest_contract() -> None:
    assert build_model_annotation_key("provider/a:b/c") == "mk1:a-b-c:fb7456513927"
