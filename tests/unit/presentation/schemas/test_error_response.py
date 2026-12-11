"""Contract tests for the public error response schema."""

import pytest
from fastapi import FastAPI
from pydantic import ValidationError

from filomesa.domain.errors.codes import AuthErrorCode, ValidationErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.infrastructure.error_handlers import ErrorHandler
from filomesa.presentation.schemas.error import ErrorResponse
from tests.factories import validate_json_object

_EXPECTED_WORKFLOW_POLICY_PROPERTIES = {
    "fallback": {
        "anyOf": [
            {"$ref": "#/$defs/WorkflowFallbackControl"},
            {"type": "null"},
        ],
    },
    "on_error": {"$ref": "#/$defs/WorkflowControl"},
    "applied": {"$ref": "#/$defs/WorkflowControl"},
    "source": {"$ref": "#/$defs/WorkflowPolicySource"},
}


def _base_error_payload() -> dict[str, object]:
    return {
        "detail": "invalid credentials",
        "error_code": AuthErrorCode.INVALID_CREDENTIALS,
        "category": "auth",
        "context": None,
        "timestamp": "2026-01-01T00:00:00+00:00",
        "expected_version": None,
        "upgrade_required": False,
    }


def test_error_response_requires_nullable_workflow_policy() -> None:
    schema = ErrorResponse.model_json_schema(mode="validation")

    assert "workflow_error_policy" in schema["required"]
    assert schema["properties"]["workflow_error_policy"] == {
        "anyOf": [
            {"$ref": "#/$defs/WorkflowErrorPolicyInfo"},
            {"type": "null"},
        ],
        "description": "Workflow error policy resolution metadata",
    }
    policy_schema = schema["$defs"]["WorkflowErrorPolicyInfo"]
    assert policy_schema["required"] == ["fallback", "on_error", "applied", "source"]
    assert policy_schema["properties"] == _EXPECTED_WORKFLOW_POLICY_PROPERTIES
    assert schema["$defs"]["WorkflowControl"]["enum"] == ["continue", "stop_workflow", "fail"]
    assert schema["$defs"]["WorkflowFallbackControl"]["enum"] == ["continue", "stop_workflow"]
    assert schema["$defs"]["WorkflowPolicySource"]["enum"] == ["fallback", "on_error"]

    with pytest.raises(ValidationError):
        ErrorResponse.model_validate(_base_error_payload())


def test_openapi_error_response_keeps_required_nullable_policy_property() -> None:
    app = FastAPI()

    @app.get("/error", responses={400: {"model": ErrorResponse}})
    async def error_route() -> dict[str, str]:  # pyright: ignore[reportUnusedFunction]  # FastAPI registers this test route
        return {"status": "ok"}

    schema = app.openapi()["components"]["schemas"]["ErrorResponse"]

    assert "workflow_error_policy" in schema["required"]
    assert schema["properties"]["workflow_error_policy"] == {
        "anyOf": [
            {"$ref": "#/components/schemas/WorkflowErrorPolicyInfo"},
            {"type": "null"},
        ],
        "description": "Workflow error policy resolution metadata",
    }


def test_error_handler_payload_with_null_policy_round_trips_through_schema() -> None:
    http_exception = ErrorHandler.to_http_exception(
        AppException(AuthErrorCode.INVALID_CREDENTIALS, message="invalid credentials")
    )
    payload = validate_json_object(http_exception.detail)

    assert payload["workflow_error_policy"] is None
    assert ErrorResponse.model_validate(payload).workflow_error_policy is None


def test_error_handler_payload_with_policy_round_trips_and_rejects_invalid_vocabulary() -> None:
    http_exception = ErrorHandler.to_http_exception(
        AppException(
            ValidationErrorCode.FIELD_INVALID,
            message="step failed",
            workflow_error_policy={
                "fallback": "continue",
                "on_error": "stop_workflow",
                "applied": "continue",
                "source": "fallback",
            },
        )
    )
    payload = validate_json_object(http_exception.detail)

    response = ErrorResponse.model_validate(payload)
    assert response.workflow_error_policy is not None
    assert response.workflow_error_policy.source == "fallback"

    invalid_payload = dict(payload)
    invalid_policy = dict(validate_json_object(payload["workflow_error_policy"]))
    invalid_policy["source"] = "not-a-policy-source"
    invalid_payload["workflow_error_policy"] = invalid_policy
    with pytest.raises(ValidationError):
        ErrorResponse.model_validate(invalid_payload)
