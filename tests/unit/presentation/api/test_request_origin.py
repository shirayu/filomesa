"""Contract tests for trusted-origin normalization and admission."""

import pytest
from starlette.requests import Request

from filomesa.presentation.api.request_origin import (
    effective_application_origin,
    is_trusted_origin_request,
    normalize_origin,
)


def _request(headers: dict[str, str]) -> Request:
    return Request(
        {
            "type": "http",
            "method": "POST",
            "path": "/",
            "scheme": "https",
            "server": ("app.example", 443),
            "query_string": b"",
            "headers": [(k.lower().encode(), v.encode()) for k, v in headers.items()],
        }
    )


@pytest.mark.parametrize("value", ["http://host:notaport", "http://host:99999"])
def test_normalize_origin_rejects_invalid_port(value: str) -> None:
    assert normalize_origin(value) is None


def test_effective_application_origin_is_none_without_host_header() -> None:
    assert effective_application_origin(_request({})) is None


def test_effective_application_origin_uses_scheme_and_host() -> None:
    assert effective_application_origin(_request({"host": "app.example"})) == "https://app.example"


def test_origin_is_checked_against_configured_origins_when_host_is_absent() -> None:
    request = _request({"origin": "https://ui.example"})
    assert is_trusted_origin_request(request, ["https://ui.example"]) is True
    assert is_trusted_origin_request(request, ["https://other.example"]) is False
