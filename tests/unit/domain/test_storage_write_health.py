"""Tests for the closed storage write-health result contract."""

from uuid import UUID

import pytest

from filomesa.domain.services.media_storage import StorageWriteHealthResult, StorageWriteHealthStatus
from filomesa.domain.services.storage_error_code import extract_storage_error_code
from filomesa.domain.value_objects.media_constraints import MediaKeyBuilder


class ProviderError(Exception):
    def __init__(self, response: object) -> None:
        super().__init__("provider error")
        self.response = response


def test_provider_error_code_is_extracted_from_boto_shaped_response() -> None:
    assert extract_storage_error_code(ProviderError({"Error": {"Code": "AccessDenied"}})) == "AccessDenied"


@pytest.mark.parametrize("response", [None, {"Error": None}, {"Error": {"Code": 5}}, "secret"])
def test_provider_error_code_extraction_rejects_unexpected_shapes(response: object) -> None:
    assert extract_storage_error_code(ProviderError(response)) is None


def test_write_health_result_drops_unsafe_provider_values() -> None:
    result = StorageWriteHealthResult.from_failure(
        StorageWriteHealthStatus.WRITE_FAILED,
        probe_key=MediaKeyBuilder.write_health_probe(UUID("00000000-0000-4000-8000-000000000001")),
        provider_error_code="Authorization: SECRET_SENTINEL",
        cause_type="ProviderError\nAuthorization: secret",
    )

    assert result.provider_error_code is None
    assert result.cause_type is None
