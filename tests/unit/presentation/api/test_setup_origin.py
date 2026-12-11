"""Tests for setup completion same-origin enforcement."""

from __future__ import annotations

import pytest
from starlette.requests import Request

from filomesa.domain.errors.codes import SetupErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.presentation.api.setup_origin import verify_setup_same_origin


def _request(headers: list[tuple[bytes, bytes]]) -> Request:
    return Request(
        {
            "type": "http",
            "method": "POST",
            "path": "/setup/complete",
            "scheme": "https",
            "server": ("setup.example", 443),
            "headers": headers,
        }
    )


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "headers",
    [
        [(b"origin", b"https://setup.example")],
        [(b"referer", b"https://setup.example/setup")],
    ],
)
async def test_same_origin_header_is_accepted(headers: list[tuple[bytes, bytes]]) -> None:
    await verify_setup_same_origin(_request(headers))


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "headers",
    [
        [],
        [(b"origin", b"https://attacker.example")],
        [(b"origin", b"not-a-url")],
        [(b"origin", b"http://setup.example")],
    ],
)
async def test_missing_or_mismatched_origin_is_rejected(headers: list[tuple[bytes, bytes]]) -> None:
    with pytest.raises(AppException) as exc_info:
        await verify_setup_same_origin(_request(headers))

    assert exc_info.value.error_code is SetupErrorCode.REQUEST_ORIGIN_REJECTED
