"""Tests for OpenAPI schema filtering."""

from typing import Any

from fastapi import FastAPI
from pydantic import BaseModel

from filomesa.infrastructure.openapi import create_filtered_openapi_schema


class _ExtraModelWithDefault(BaseModel):
    """Standalone model used to test the extra_schema_models injection mechanism."""

    required_field: str
    optional_field: str | None = None


def _build_app() -> FastAPI:
    app = FastAPI(title="Test API", version="1.0", description="desc")

    @app.get("/api/health")
    async def api_health() -> dict[str, str]:  # pyright: ignore[reportUnusedFunction]  # FastAPI registers this route
        return {"status": "ok"}

    @app.get("/auth/login")
    async def auth_login() -> dict[str, str]:  # pyright: ignore[reportUnusedFunction]  # FastAPI registers this route
        return {"status": "ok"}

    @app.get("/api/models")
    async def api_models() -> dict[str, str]:  # pyright: ignore[reportUnusedFunction]  # FastAPI registers this route
        return {"status": "ok"}

    @app.get("/assets/logo.png")
    async def assets_logo() -> dict[str, str]:  # pyright: ignore[reportUnusedFunction]  # FastAPI registers this route
        return {"status": "ok"}

    return app


def test_create_filtered_openapi_schema_filters_api_paths() -> None:
    app = _build_app()

    schema = create_filtered_openapi_schema(app)

    assert "/api/health" in schema["paths"]
    assert "/auth/login" in schema["paths"]
    assert "/api/models" in schema["paths"]
    assert "/assets/logo.png" not in schema["paths"]


def test_create_filtered_openapi_schema_respects_cached_schema() -> None:
    app = _build_app()
    cached_schema: dict[str, Any] = {"paths": {"/cached": {"get": {}}}}
    app.openapi_schema = cached_schema

    result = create_filtered_openapi_schema(app)

    assert result is cached_schema
    assert app.openapi_schema is cached_schema


def test_create_filtered_openapi_schema_custom_prefixes() -> None:
    app = _build_app()

    schema = create_filtered_openapi_schema(app, api_prefixes=("/custom",))

    assert schema["paths"] == {}


def test_create_filtered_openapi_schema_includes_extra_schema_models() -> None:
    """Models with no backing endpoint must be added via extra_schema_models.

    FastAPI/get_openapi only collects schemas reachable from route request/response
    models, so a frontend-only validation contract (e.g. ChatPortableImportDocument)
    would otherwise be silently absent from generated frontend types/zod.
    """
    app = _build_app()

    schema = create_filtered_openapi_schema(app, extra_schema_models=(_ExtraModelWithDefault,))

    schemas = schema["components"]["schemas"]
    assert "_ExtraModelWithDefault" in schemas


def test_create_filtered_openapi_schema_strips_default_from_extra_schema_models() -> None:
    """Match FastAPI's own get_openapi() convention for response schemas.

    FastAPI's response schema generation never emits "default" (see
    ChatMessageResponse.continuation_source_message_id in the generated
    OpenAPI). pydantic.json_schema.models_json_schema does emit it regardless
    of mode; if extra_schema_models kept it, optional fields would generate as
    required-with-default in frontend zod/types instead of plain optional,
    diverging from every sibling response schema.
    """
    app = _build_app()

    schema = create_filtered_openapi_schema(app, extra_schema_models=(_ExtraModelWithDefault,))
    schemas = schema["components"]["schemas"]

    for field_name, prop in schemas["_ExtraModelWithDefault"]["properties"].items():
        assert "default" not in prop, f"_ExtraModelWithDefault.{field_name} must not carry a default key"
