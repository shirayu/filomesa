"""Upload media API contract tests."""

from fastapi import FastAPI

from filomesa.presentation.api.media import router as media_router


def test_upload_media_openapi_declares_user_visible_error_responses() -> None:
    app = FastAPI()
    app.include_router(media_router)

    schema = app.openapi()
    responses = schema["paths"]["/api/media/uploads"]["post"]["responses"]

    assert {"401", "403", "413", "422", "429", "500"}.issubset(responses)
    for status_code in ("403", "429", "500"):
        content = responses[status_code]["content"]["application/json"]
        assert content["schema"]["$ref"] == "#/components/schemas/ErrorResponse"
