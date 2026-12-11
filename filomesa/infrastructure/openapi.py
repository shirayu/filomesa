"""OpenAPI schema utilities."""

from typing import Any

from fastapi import FastAPI
from fastapi.openapi.utils import get_openapi
from pydantic import BaseModel, TypeAdapter
from pydantic.json_schema import models_json_schema

from filomesa.domain.value_objects.streaming_error import StreamingErrorType

_COMPONENT_REF_TEMPLATE = "#/components/schemas/{model}"


def _strip_defaults(schema: dict[str, Any]) -> dict[str, Any]:
    """Drop "default" keys FastAPI's own response-schema generation never emits.

    pydantic.json_schema.models_json_schema includes "default" for optional
    fields regardless of mode, but FastAPI's get_openapi() (used for every
    other schema here) omits it for response models. Without this, generated
    frontend types/zod for this schema would diverge from the sibling
    response-derived schemas by making optional fields required-with-default
    instead of plain optional.
    """
    stripped = {k: v for k, v in schema.items() if k != "default"}
    properties: dict[str, Any] | None = stripped.get("properties")
    if properties is not None:
        stripped["properties"] = {name: _strip_defaults(prop) for name, prop in properties.items()}
    return stripped


def create_filtered_openapi_schema(
    app: FastAPI,
    api_prefixes: tuple[str, ...] = ("/auth", "/api", "/health"),
    extra_schema_models: tuple[type[BaseModel], ...] = (),
) -> dict[str, Any]:
    """Create OpenAPI schema filtered to include only API endpoints.

    This function generates an OpenAPI schema that includes only paths starting
    with API prefixes (AUTH, API), excluding static file endpoints like ASSETS.

    Args:
        app: FastAPI application instance.
        api_prefixes: Path prefixes to keep.
        extra_schema_models: Models with no backing endpoint (e.g. frontend-only
            validation contracts) that must still be added to components/schemas,
            since FastAPI/get_openapi only collects schemas reachable from route
            request/response models. Callers own which models qualify, keeping
            this infrastructure module free of presentation-layer imports.

    Returns:
        Filtered OpenAPI schema dictionary.
    """
    if app.openapi_schema:
        return app.openapi_schema

    # Define which prefixes should be included in the API schema
    # This excludes ASSETS which is for static files, not API endpoints
    # api_prefixes parameter is used directly

    openapi_schema: dict[str, Any] = get_openapi(
        title=app.title,
        version=app.version,
        description=app.description,
        routes=app.routes,
    )

    # Filter paths to only include API endpoints
    filtered_paths = {
        path: methods for path, methods in openapi_schema["paths"].items() if path.startswith(api_prefixes)
    }

    openapi_schema["paths"] = filtered_paths
    schemas = openapi_schema.setdefault("components", {}).setdefault("schemas", {})
    schemas["StreamingErrorType"] = TypeAdapter(StreamingErrorType).json_schema()

    if extra_schema_models:
        _, extra_root_schema = models_json_schema(
            [(model, "validation") for model in extra_schema_models],
            ref_template=_COMPONENT_REF_TEMPLATE,
        )
        for name, schema in extra_root_schema.get("$defs", {}).items():
            schemas.setdefault(name, _strip_defaults(schema))

    app.openapi_schema = openapi_schema
    return app.openapi_schema
