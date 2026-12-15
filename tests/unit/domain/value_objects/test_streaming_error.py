"""Public streaming error detail projection contract."""

import pytest

from filomesa.domain.errors.codes import ChatErrorCode, ExternalApiErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.streaming_error import (
    StreamingErrorDetail,
    StreamingErrorType,
    project_streaming_error_context,
    project_streaming_error_detail,
)


def test_missing_streaming_error_detail_remains_absent() -> None:
    assert project_streaming_error_detail(None) is None


def test_streaming_error_detail_normalizes_control_whitespace() -> None:
    assert project_streaming_error_detail(" provider\nerror\x00detail ") == "provider error detail"


def test_context_projection_keeps_allowed_diagnostics_and_drops_unknown_keys() -> None:
    context = {"status_code": 400, "prompt_length": 5120, "context_limit": 4096, "request_body": "secret"}

    assert project_streaming_error_context(context, ChatErrorCode.CONTEXT_SIZE_EXCEEDED) == {
        "status_code": 400,
        "prompt_length": 5120,
        "context_limit": 4096,
    }


def test_context_projection_rejects_boolean_provider_code() -> None:
    assert project_streaming_error_context({"provider_code": True}, ChatErrorCode.CONTEXT_SIZE_EXCEEDED) is None


@pytest.mark.parametrize(
    "invalid",
    ["5120", 5120.0, 0, -1, True],
)
def test_context_projection_omits_both_overflow_values_when_one_is_invalid(invalid: object) -> None:
    assert project_streaming_error_context(
        {"status_code": 400, "prompt_length": invalid, "context_limit": 4096}, ChatErrorCode.CONTEXT_SIZE_EXCEEDED
    ) == {"status_code": 400}
    assert project_streaming_error_context(
        {"status_code": 400, "prompt_length": 5120, "context_limit": invalid}, ChatErrorCode.CONTEXT_SIZE_EXCEEDED
    ) == {"status_code": 400}


def test_context_projection_omits_overflow_value_without_its_pair() -> None:
    assert project_streaming_error_context({"prompt_length": 5120}, ChatErrorCode.CONTEXT_SIZE_EXCEEDED) is None


def test_unrelated_provider_failure_excludes_overflow_pair_from_sse() -> None:
    error = AppException(
        ExternalApiErrorCode.OPENAI_ERROR,
        "Model not found",
        context={"status_code": 404, "prompt_length": 5120, "context_limit": 4096},
    )

    detail = StreamingErrorDetail.from_exception(error, StreamingErrorType.API_ERROR)

    assert detail.context == {"status_code": 404}
