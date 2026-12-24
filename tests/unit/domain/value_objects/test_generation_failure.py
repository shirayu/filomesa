"""Closed failure diagnosis attached to a generation result."""

import uuid

import pytest
from pydantic import ValidationError

from filomesa.domain.errors.codes import ExternalApiErrorCode, is_error_code
from filomesa.domain.value_objects.generation_record import (
    GenerationFailure,
    GenerationFailureSource,
    GenerationResult,
    StreamFailurePhase,
)

ERROR_ID = uuid.UUID("0191d3a4-0000-7000-8000-000000000001")


def test_failure_vocabularies_are_closed_to_the_documented_values() -> None:
    assert [item.value for item in GenerationFailureSource] == ["server_observed", "client_reported"]
    assert [item.value for item in StreamFailurePhase] == [
        "first-token",
        "inter-chunk",
        "provider_disconnect",
        "provider_eof",
        "provider_load_eof",
    ]


def test_result_written_before_the_field_existed_has_no_failure() -> None:
    assert GenerationResult.model_validate({"finish_reason": "stop"}).failure is None


def test_failure_keeps_its_wire_shape() -> None:
    result = GenerationResult(
        failure=GenerationFailure(
            source=GenerationFailureSource.SERVER_OBSERVED,
            error_id=ERROR_ID,
            error_code=ExternalApiErrorCode.OPENAI_STREAM_INTERRUPTED,
            phase=StreamFailurePhase.PROVIDER_LOAD_EOF,
        )
    )

    wire = result.model_dump(mode="json", exclude_none=True)

    assert wire == {
        "failure": {
            "source": "server_observed",
            "error_id": "0191d3a4-0000-7000-8000-000000000001",
            "error_code": "error.externalApi.openaiStreamInterrupted",
            "phase": "provider_load_eof",
        }
    }
    assert GenerationResult.model_validate(wire) == result


def test_failure_requires_a_source_and_drops_unowned_diagnostics() -> None:
    with pytest.raises(ValidationError):
        GenerationFailure.model_validate({"error_id": str(ERROR_ID)})

    failure = GenerationFailure.model_validate({"source": "client_reported", "detail": "raw provider body"})
    assert failure.model_dump(exclude_none=True) == {"source": "client_reported"}


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("error.externalApi.openaiError", True),
        ("error.chat.modelUnavailable", True),
        ("error.removed", False),
        (None, False),
    ],
)
def test_error_code_membership(raw: object, expected: bool) -> None:
    assert is_error_code(raw) is expected
