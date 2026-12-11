"""Provider request URL contract: metadata destinations are rejected on every URL field."""

from typing import Any

import pytest
from pydantic import ValidationError

from filomesa.presentation.schemas.requests.provider import (
    CreateProviderRequest,
    ProviderDraftModelTestRequest,
    UpdateProviderRequest,
)

URL_FIELDS = ("base_url", "model_management_url")

REJECTED_HOSTS = (
    "169.254.169.254",
    "169.254.0.1",
    "[fd00:ec2::254]",
    "[FD00:EC2:0:0:0:0:0:254]",
    "metadata.google.internal",
    "METADATA.Google.Internal",
    "metadata.google.internal.",
    "2852039166",
    "0xa9fea9fe",
    "0251.0376.0251.0376",
    "169.254.43518",
    "[::ffff:169.254.169.254]",
    "[::ffff:a9fe:a9fe]",
    "169\u3002254\u3002169\u3002254",  # ideographic full stop
    "\u2460\u2465\u2468.254.169.254",  # circled digits
    "metadata.google.internal\u3002",
    "169.254.169.254.",
    "[fd00:ec2::254%25eth0]",
    f"{'a' * 64}.example.com",
)

ACCEPTED_HOSTS = (
    "localhost:8080",
    "192.168.1.10",
    "[::1]:8080",
    "169.253.1.1",
)


REJECTED_URLS = (
    *(f"http://{host}/v1" for host in REJECTED_HOSTS),
    "ftp://example.com/v1",
    "file:///etc/passwd",
)
ACCEPTED_URLS = (
    *(f"http://{host}/v1" for host in ACCEPTED_HOSTS),
    "https://example.com/v1",
)


def _create(field: str, url: str) -> Any:
    payload: dict[str, Any] = {
        "id": "provider",
        "name": "Provider",
        "provider_type": "openai_compatible",
        "base_url": "https://example.com/v1",
    }
    payload[field] = url
    return CreateProviderRequest.model_validate(payload)


def _update(field: str, url: str) -> Any:
    return UpdateProviderRequest.model_validate({field: url})


def _draft(field: str, url: str) -> Any:
    payload: dict[str, Any] = {"provider_type": "openai_compatible", "base_url": "https://example.com/v1"}
    payload[field] = url
    return ProviderDraftModelTestRequest.model_validate(payload)


BUILDERS = (_create, _update, _draft)


@pytest.mark.parametrize("builder", BUILDERS)
@pytest.mark.parametrize("field", URL_FIELDS)
@pytest.mark.parametrize("url", REJECTED_URLS)
def test_provider_requests_reject_metadata_and_non_http_urls(builder: Any, field: str, url: str) -> None:
    with pytest.raises(ValidationError):
        builder(field, url)


@pytest.mark.parametrize("builder", BUILDERS)
@pytest.mark.parametrize("field", URL_FIELDS)
@pytest.mark.parametrize("url", ACCEPTED_URLS)
def test_provider_requests_accept_local_and_public_urls(builder: Any, field: str, url: str) -> None:
    assert getattr(builder(field, url), field) == url


@pytest.mark.parametrize("builder", (_create, _update))
def test_provider_requests_reject_userinfo_query_and_fragment(builder: Any) -> None:
    for url in ("https://user:pw@example.com/v1", "https://example.com/v1?key=1", "https://example.com/v1#x"):
        with pytest.raises(ValidationError):
            builder("base_url", url)


def test_update_and_create_allow_absent_optional_urls() -> None:
    assert UpdateProviderRequest.model_validate({}).base_url is None
    assert UpdateProviderRequest.model_validate({"model_management_url": None}).model_management_url is None
    create = CreateProviderRequest.model_validate(
        {
            "id": "provider",
            "name": "Provider",
            "provider_type": "openai_compatible",
            "base_url": "https://example.com/v1",
            "model_management_url": None,
        }
    )
    assert create.model_management_url is None
    draft = ProviderDraftModelTestRequest.model_validate(
        {
            "provider_type": "openai_compatible",
            "base_url": "https://example.com/v1",
            "model_management_url": None,
        }
    )
    assert draft.model_management_url is None
