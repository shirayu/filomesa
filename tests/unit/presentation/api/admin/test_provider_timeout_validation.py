"""Independent boundary tests for provider timeout seconds."""

import pytest
from pydantic import ValidationError

from filomesa.domain.value_objects.system_config import ApiKeyUpdateMode
from filomesa.presentation.schemas.requests.admin import ApiKeyUpdate, UpdateLlmProviderSettingsRequest
from filomesa.presentation.schemas.requests.provider import (
    CreateProviderRequest,
    ProviderDraftModelTestRequest,
    UpdateProviderRequest,
)
from filomesa.presentation.schemas.responses.admin import LLMProviderSettingsResponse

TIMEOUT_FIELDS = (
    "timeout_seconds",
    "stream_first_token_timeout_seconds",
    "stream_inter_chunk_timeout_seconds",
)


def _provider_payload() -> dict[str, object]:
    return {
        "id": "provider",
        "name": "Provider",
        "provider_type": "openai_compatible",
        "base_url": "https://example.com/v1",
        "api_key": None,
        "model_management_url": "https://example.com/models",
        "timeout_seconds": 30,
        "stream_first_token_timeout_seconds": 20,
        "stream_inter_chunk_timeout_seconds": 10,
    }


@pytest.mark.parametrize("field_name", TIMEOUT_FIELDS)
@pytest.mark.parametrize("invalid_value", [-1, 7.5])
def test_provider_request_boundaries_reject_negative_and_fractional_seconds(
    field_name: str, invalid_value: int | float
) -> None:
    payload = _provider_payload()
    payload[field_name] = invalid_value

    with pytest.raises(ValidationError):
        CreateProviderRequest.model_validate(payload)
    with pytest.raises(ValidationError):
        UpdateProviderRequest.model_validate({field_name: invalid_value})


def test_provider_request_boundaries_accept_non_negative_integer_seconds() -> None:
    payload = _provider_payload()
    streaming_timeout_fields = TIMEOUT_FIELDS[1:]
    for field_name in streaming_timeout_fields:
        payload[field_name] = 0

    created = CreateProviderRequest.model_validate(payload)
    updated = UpdateProviderRequest.model_validate(dict.fromkeys(streaming_timeout_fields, 0))

    assert all(getattr(created, field_name) == 0 for field_name in streaming_timeout_fields)
    assert all(getattr(updated, field_name) == 0 for field_name in streaming_timeout_fields)


@pytest.mark.parametrize("timeout_seconds", [0, 601])
def test_provider_management_requests_reject_timeout_outside_contract(timeout_seconds: int) -> None:
    payload = _provider_payload()
    payload["timeout_seconds"] = timeout_seconds

    with pytest.raises(ValidationError):
        CreateProviderRequest.model_validate(payload)
    with pytest.raises(ValidationError):
        UpdateProviderRequest.model_validate({"timeout_seconds": timeout_seconds})


@pytest.mark.parametrize("timeout_seconds", [1, 600])
def test_provider_management_requests_accept_timeout_contract_boundaries(timeout_seconds: int) -> None:
    payload = _provider_payload()
    payload["timeout_seconds"] = timeout_seconds

    assert CreateProviderRequest.model_validate(payload).timeout_seconds == timeout_seconds
    assert UpdateProviderRequest.model_validate({"timeout_seconds": timeout_seconds}).timeout_seconds == timeout_seconds


@pytest.mark.parametrize("name", ["", "x" * 129])
def test_provider_management_requests_reject_name_outside_contract(name: str) -> None:
    payload = _provider_payload()
    payload["name"] = name

    with pytest.raises(ValidationError):
        CreateProviderRequest.model_validate(payload)
    with pytest.raises(ValidationError):
        UpdateProviderRequest.model_validate({"name": name})


@pytest.mark.parametrize("name", ["x", "x" * 128])
def test_provider_management_requests_accept_name_contract_boundaries(name: str) -> None:
    payload = _provider_payload()
    payload["name"] = name

    assert CreateProviderRequest.model_validate(payload).name == name
    assert UpdateProviderRequest.model_validate({"name": name}).name == name


def test_provider_partial_update_keeps_omitted_constrained_fields_absent() -> None:
    request = UpdateProviderRequest.model_validate({})

    assert request.model_fields_set == set()
    assert request.name is None
    assert request.timeout_seconds is None


def test_provider_request_schemas_publish_the_same_fixed_bounds() -> None:
    for request_model in (CreateProviderRequest, UpdateProviderRequest):
        properties = request_model.model_json_schema()["properties"]
        name_schema = properties["name"]
        if "anyOf" in name_schema:
            name_schema = name_schema["anyOf"][0]
        assert name_schema["minLength"] == 1
        assert name_schema["maxLength"] == 128
        timeout_schema = properties["timeout_seconds"]
        assert timeout_schema["minimum"] == 1
        if "anyOf" in timeout_schema:
            timeout_schema = timeout_schema["anyOf"][0]
        assert timeout_schema["maximum"] == 600


@pytest.mark.parametrize("field_name", TIMEOUT_FIELDS)
def test_provider_response_boundary_accepts_non_negative_integer_seconds(field_name: str) -> None:
    payload = _provider_payload()
    payload[field_name] = 0

    response = LLMProviderSettingsResponse.model_validate(payload)

    assert getattr(response, field_name) == 0


@pytest.mark.parametrize("field_name", TIMEOUT_FIELDS)
@pytest.mark.parametrize("invalid_value", [-1, 7.5])
def test_provider_response_boundary_rejects_negative_and_fractional_seconds(
    field_name: str, invalid_value: int | float
) -> None:
    payload = _provider_payload()
    payload[field_name] = invalid_value

    with pytest.raises(ValidationError):
        LLMProviderSettingsResponse.model_validate(payload)


@pytest.mark.parametrize("invalid_value", [-1, 7.5])
def test_llm_provider_settings_request_rejects_invalid_timeout_seconds(invalid_value: int | float) -> None:
    with pytest.raises(ValidationError):
        UpdateLlmProviderSettingsRequest.model_validate(
            {
                "provider_type": "openai_compatible",
                "base_url": "https://example.com/v1",
                "api_key": ApiKeyUpdate(mode=ApiKeyUpdateMode.KEEP),
                "timeout_seconds": invalid_value,
                "model_management_url": "https://example.com/models",
            }
        )


@pytest.mark.parametrize(
    "field_name",
    ["base_url", "model_management_url"],
)
@pytest.mark.parametrize(
    "unsafe_suffix",
    ["?api_key=url-secret", "#url-secret", "user:pass@"],
)
def test_draft_provider_request_rejects_secret_bearing_urls(field_name: str, unsafe_suffix: str) -> None:
    payload = {
        "provider_type": "openai_compatible",
        "base_url": "https://example.com/v1",
        "model_management_url": "https://example.com/models",
    }
    payload[field_name] = (
        f"https://{unsafe_suffix}example.com/v1"
        if unsafe_suffix.endswith("@")
        else f"https://example.com/v1{unsafe_suffix}"
    )

    with pytest.raises(ValidationError):
        ProviderDraftModelTestRequest.model_validate(payload)


@pytest.mark.parametrize(
    "field_name",
    ["stream_first_token_timeout_seconds", "stream_inter_chunk_timeout_seconds"],
)
def test_draft_provider_request_rejects_streaming_timeout_fields(field_name: str) -> None:
    payload = {
        "provider_type": "openai_compatible",
        "base_url": "https://example.com/v1",
        "model_management_url": "https://example.com/models",
        field_name: 1,
    }

    with pytest.raises(ValidationError):
        ProviderDraftModelTestRequest.model_validate(payload)


def test_draft_provider_request_accepts_omitted_management_url_as_none() -> None:
    request = ProviderDraftModelTestRequest.model_validate(
        {
            "provider_type": "openai_compatible",
            "base_url": "https://example.com/v1",
            "model_management_url": None,
        }
    )

    assert request.model_management_url is None


def test_draft_provider_request_rejects_out_of_range_url_port() -> None:
    with pytest.raises(ValidationError, match=r"valid absolute HTTP\(S\) URLs"):
        ProviderDraftModelTestRequest.model_validate(
            {
                "provider_type": "openai_compatible",
                "base_url": "https://example.com:65536/v1",
            }
        )
