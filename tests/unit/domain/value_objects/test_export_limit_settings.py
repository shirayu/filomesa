"""Independent contract fixtures for export and import limits."""

import pytest
from pydantic import ValidationError

from filomesa.domain.value_objects.system_config import ExportLimitSettings
from filomesa.presentation.schemas.requests.admin import UpdateExportLimitSettingsRequest
from filomesa.presentation.schemas.responses.admin import ExportLimitSettingsResponse
from filomesa.usecase.export.import_chat_archive import ArchiveLimits

EXPORT_LIMIT_CONTRACT = {
    "zip_max_sessions": {"default": 30, "valid": 1},
    "zip_max_media_total_bytes": {"default": 524288000, "valid": 1},
    "zip_import_max_archive_bytes": {"default": 104857600, "valid": 1},
    "zip_import_max_uncompressed_bytes": {"default": 524288000, "valid": 1},
    "zip_import_max_members": {"default": 1000, "valid": 1},
    "export_job_retention_seconds": {"default": 86400, "valid": 1},
    "export_job_max_archive_bytes": {"default": 2147483648, "valid": 1},
}


@pytest.mark.parametrize("field_name", tuple(EXPORT_LIMIT_CONTRACT))
@pytest.mark.parametrize("invalid_value", [0, -1, 1.5])
def test_export_limit_domain_rejects_non_positive_or_non_integer_values(
    field_name: str,
    invalid_value: object,
) -> None:
    with pytest.raises(ValidationError):
        ExportLimitSettings.model_validate({field_name: invalid_value})


@pytest.mark.parametrize("field_name,expectation", EXPORT_LIMIT_CONTRACT.items())
def test_export_limit_contract_accepts_one_and_keeps_literal_defaults(
    field_name: str,
    expectation: dict[str, int],
) -> None:
    assert ExportLimitSettings.model_validate({field_name: expectation["valid"]}).model_dump()[field_name] == 1
    assert ExportLimitSettings().model_dump()[field_name] == expectation["default"]


@pytest.mark.parametrize("schema_type", [UpdateExportLimitSettingsRequest, ExportLimitSettingsResponse])
@pytest.mark.parametrize("field_name", tuple(EXPORT_LIMIT_CONTRACT))
def test_export_limit_api_schemas_reject_zero_and_accept_one(
    schema_type: type[ExportLimitSettings],
    field_name: str,
) -> None:
    payload = {name: expectation["valid"] for name, expectation in EXPORT_LIMIT_CONTRACT.items()}
    payload[field_name] = 0
    with pytest.raises(ValidationError):
        schema_type.model_validate(payload)

    payload[field_name] = 1
    assert schema_type.model_validate(payload).model_dump()[field_name] == 1


@pytest.mark.parametrize("archive_field", ["max_archive_bytes", "max_uncompressed_bytes", "max_members"])
def test_archive_limits_reject_zero_and_accept_one(archive_field: str) -> None:
    with pytest.raises(ValidationError):
        ArchiveLimits.model_validate({archive_field: 0})

    assert ArchiveLimits.model_validate({archive_field: 1}).model_dump()[archive_field] == 1
