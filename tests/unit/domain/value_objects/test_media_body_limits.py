"""HTTP body cap contract for upload and import endpoints."""

import pytest

from filomesa.domain.value_objects.media_constraints import (
    HTTP_ENVELOPE_ALLOWANCE_BYTES,
    UploadPurpose,
    request_body_max_bytes,
    upload_max_bytes,
)

_MIB = 1024 * 1024


def test_envelope_allowance_is_one_mib() -> None:
    assert HTTP_ENVELOPE_ALLOWANCE_BYTES == 1 * _MIB


@pytest.mark.parametrize(
    ("purpose", "expected"),
    [(UploadPurpose.VISION, 20 * _MIB), (UploadPurpose.AUDIO, 25 * _MIB)],
)
def test_upload_max_bytes_is_purpose_specific(purpose: UploadPurpose, expected: int) -> None:
    assert upload_max_bytes(purpose) == expected


@pytest.mark.parametrize(
    ("import_limit", "expected"),
    [
        (100 * _MIB, 101 * _MIB),  # import limit dominates
        (3 * _MIB, 26 * _MIB),  # audio limit dominates
        (25 * _MIB, 26 * _MIB),  # tie
        (1, 26 * _MIB),
    ],
)
def test_request_body_cap_is_largest_file_limit_plus_allowance(import_limit: int, expected: int) -> None:
    assert request_body_max_bytes(import_limit) == expected
