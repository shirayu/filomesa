"""OpenAPI contract tests for whole-account export job operations."""

from fastapi import FastAPI

from filomesa.presentation.api.export_jobs import router as export_job_router


def test_export_job_openapi_declares_conflict_and_cancel_acceptance_responses() -> None:
    """The public schema exposes every documented create and cancel outcome."""
    app = FastAPI()
    app.include_router(export_job_router)

    schema = app.openapi()
    paths = schema["paths"]
    create_responses = paths["/api/exports"]["post"]["responses"]
    cancel_responses = paths["/api/exports/{job_id}/cancel"]["post"]["responses"]

    assert {"401", "409", "500"}.issubset(create_responses)
    assert {"200", "202", "404", "409", "422", "500"}.issubset(cancel_responses)
    assert create_responses["409"]["content"]["application/json"]["schema"]["$ref"] == (
        "#/components/schemas/ErrorResponse"
    )
    assert cancel_responses["202"]["content"]["application/json"]["schema"]["$ref"] == (
        "#/components/schemas/ExportJobStatusResponse"
    )
