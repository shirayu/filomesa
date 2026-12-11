"""Request-scoped provider option parsing and error translation contracts."""

from collections.abc import Callable
from typing import Any

import pytest

from filomesa.domain.errors.codes import ValidationErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.provider_options import ProviderOptions, ProviderRequestOptions
from filomesa.usecase.chat.provider_option_parsing import parse_provider_options, parse_provider_request_options


@pytest.mark.parametrize(
    ("parser", "key"),
    [
        (parse_provider_options, "provider_options"),
        (parse_provider_request_options, "provider_request_options"),
    ],
)
def test_missing_provider_options_returns_none_and_consumes_key(
    parser: Callable[[dict[str, Any]], object],
    key: str,
) -> None:
    raw = {key: None}
    result = parser(raw)

    assert result is None
    assert raw == {}


def test_provider_options_preserves_domain_value_and_validates_mapping() -> None:
    expected = ProviderOptions(order=["provider-a"])
    existing = {"provider_options": expected}
    parsed = {"provider_options": {"order": ["provider-b"]}}

    assert parse_provider_options(existing) is expected
    assert parse_provider_options(parsed) == ProviderOptions(order=["provider-b"])
    assert existing == parsed == {}


def test_provider_options_maps_invalid_mapping_and_rejects_other_payload_types() -> None:
    with pytest.raises(AppException) as invalid:
        parse_provider_options({"provider_options": {"unknown": True}})
    with pytest.raises(AppException) as unsupported:
        parse_provider_options({"provider_options": ["provider-a"]})

    assert invalid.value.error_code == ValidationErrorCode.FIELD_INVALID
    assert unsupported.value.error_code == ValidationErrorCode.FIELD_INVALID
    assert "Unsupported provider_options payload type: list" in (unsupported.value.message or "")


def test_provider_request_options_accepts_existing_or_mapping_value() -> None:
    expected = ProviderRequestOptions.model_validate({"chat_template_kwargs": {"target_lang": "ja"}})
    existing = {"provider_request_options": expected}
    parsed = {"provider_request_options": {"chat_template_kwargs": {"target_lang": "en"}}}

    assert parse_provider_request_options(existing) is expected
    assert parse_provider_request_options(parsed) == ProviderRequestOptions.model_validate(
        {"chat_template_kwargs": {"target_lang": "en"}}
    )
    assert existing == parsed == {}


@pytest.mark.parametrize(
    ("payload", "expected_code"),
    [
        ({"unknown": True}, ValidationErrorCode.FIELD_INVALID),
        ({"chat_template_kwargs": {"nested": {"object": "value"}}}, ValidationErrorCode.FIELD_INVALID),
        (["not", "an", "object"], ValidationErrorCode.FIELD_INVALID),
    ],
)
def test_provider_request_option_errors_map_schema_errors(payload: object, expected_code: ValidationErrorCode) -> None:
    with pytest.raises(AppException) as error:
        parse_provider_request_options({"provider_request_options": payload})

    assert error.value.error_code == expected_code
