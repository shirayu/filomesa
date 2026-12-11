#!/usr/bin/env python3

import json
import sys
from pathlib import Path
from typing import Any, cast

from scripts.packages.semantic_types.backend_scanner import collect_brand_map
from scripts.packages.semantic_types.policy import load_policy

# FastAPI's default operationId is `sanitize(f"{route.name}{route.path_format}")
# + "_" + method` (see fastapi.utils.generate_unique_id), so it is never exactly the
# route function name -- only prefixed by it. Route function names are unique per
# collect_brand_map, and operationIds are unique per OpenAPI spec, so the longest
# route function name that prefixes a given operationId is an unambiguous match.
_OPERATION_ID_SEPARATOR = "_"


JsonDict = dict[str, Any]


def _inject_leaf(schema: JsonDict, brand: str) -> None:
    """Tag the leaf UUID/string schema node(s) reachable from `schema` with `x-brand`."""
    any_of = schema.get("anyOf")
    if isinstance(any_of, list):
        for branch in cast(list[Any], any_of):
            if isinstance(branch, dict) and cast(JsonDict, branch).get("type") != "null":
                _inject_leaf(cast(JsonDict, branch), brand)
        return
    items = schema.get("items")
    if schema.get("type") == "array" and isinstance(items, dict):
        _inject_leaf(cast(JsonDict, items), brand)
        return
    if "$ref" in schema:
        return
    schema["x-brand"] = brand


def _inject_schema_properties(openapi: JsonDict, brand_map: dict[str, str]) -> int:
    injected = 0
    schemas = cast(JsonDict, openapi.get("components", {}).get("schemas", {}))
    for schema_name, schema in schemas.items():
        properties = cast(JsonDict, cast(JsonDict, schema).get("properties", {}))
        for field_name, field_schema in properties.items():
            brand = _resolve_schema_property_brand(schema_name, field_name, brand_map)
            if brand is not None and isinstance(field_schema, dict):
                _inject_leaf(cast(JsonDict, field_schema), brand)
                injected += 1
    return injected


def _resolve_schema_property_brand(schema_name: str, field_name: str, brand_map: dict[str, str]) -> str | None:
    direct = brand_map.get(f"{schema_name}.{field_name}")
    if direct is not None:
        return direct
    # FastAPI names a model used in both request and response positions as
    # `Model-Input` / `Model-Output`; models used in only one position can also
    # surface as `ModelInput` / `ModelOutput` after generator normalization.
    for suffix in ("-Input", "-Output", "Input", "Output"):
        if schema_name.endswith(suffix):
            direct = brand_map.get(f"{schema_name[: -len(suffix)]}.{field_name}")
            if direct is not None:
                return direct
    casefolded_matches = {
        brand
        for key, brand in brand_map.items()
        if key.rsplit(".", 1)[0].casefold() == schema_name.casefold() and key.endswith(f".{field_name}")
    }
    if len(casefolded_matches) == 1:
        return casefolded_matches.pop()
    return None


def _function_scoped_parameter_map(brand_map: dict[str, str]) -> dict[str, str]:
    """Keep only `{function}.{parameter}` entries (schema properties use `{Class}.{field}`,
    and Pydantic model names are conventionally capitalized, so a lowercase-leading key
    identifies a route function scope)."""
    return {key: brand for key, brand in brand_map.items() if key[:1].islower()}


def _unique_field_brand_map(brand_map: dict[str, str]) -> dict[str, str]:
    """Return field-name brands that are unambiguous across all scanned declarations.

    FastAPI expands a Pydantic model passed through ``Depends()`` into operation query
    parameters.  That expansion retains the field name but removes the request-model
    scope that the backend scanner records.  A field name can recover its brand only
    when every semantic declaration using that name agrees; ambiguous names are left
    untagged rather than guessed.
    """
    candidates: dict[str, set[str]] = {}
    for key, brand in brand_map.items():
        _, separator, field_name = key.rpartition(".")
        if not separator:
            continue
        candidates.setdefault(field_name, set()).add(brand)
    return {field_name: next(iter(brands)) for field_name, brands in candidates.items() if len(brands) == 1}


def _resolve_parameter_brand(operation_id: str, parameter_name: str, parameter_map: dict[str, str]) -> str | None:
    # Strip the trailing "_<method>" that FastAPI always appends last, then require an
    # exact match or a "<function_name>_" prefix so e.g. "get_user" never matches
    # "get_user_settings...".
    route_path = operation_id.rsplit(_OPERATION_ID_SEPARATOR, 1)[0]
    candidates = [
        function_name
        for function_name in {key.rsplit(".", 1)[0] for key in parameter_map}
        if route_path == function_name or route_path.startswith(function_name + _OPERATION_ID_SEPARATOR)
    ]
    if not candidates:
        return None
    best_match = max(candidates, key=len)
    return parameter_map.get(f"{best_match}.{parameter_name}")


def _inject_operation_parameters(openapi: JsonDict, brand_map: dict[str, str]) -> int:
    injected = 0
    parameter_map = _function_scoped_parameter_map(brand_map)
    unique_field_brands = _unique_field_brand_map(brand_map)
    paths = cast(JsonDict, openapi.get("paths", {}))
    for path_item in paths.values():
        for operation in cast(JsonDict, path_item).values():
            if not isinstance(operation, dict) or "operationId" not in operation:
                continue
            operation = cast(JsonDict, operation)
            operation_id = cast(str, operation["operationId"])
            for parameter in cast(list[JsonDict], operation.get("parameters", [])):
                if parameter.get("in") not in {"path", "query"}:
                    continue
                parameter_name = cast(str, parameter["name"])
                brand = _resolve_parameter_brand(operation_id, parameter_name, parameter_map)
                if brand is None and parameter.get("in") == "query":
                    brand = unique_field_brands.get(parameter_name)
                schema = parameter.get("schema")
                if brand is not None and isinstance(schema, dict):
                    _inject_leaf(cast(JsonDict, schema), brand)
                    injected += 1
    return injected


def inject_brand_tags(openapi: JsonDict, brand_map: dict[str, str]) -> tuple[int, int]:
    schema_count = _inject_schema_properties(openapi, brand_map)
    parameter_count = _inject_operation_parameters(openapi, brand_map)
    return schema_count, parameter_count


def main() -> int:
    if len(sys.argv) != 3:
        print("Usage: inject-brand-tags.py <input_file> <output_file>")
        return 1

    input_file = Path(sys.argv[1])
    output_file = Path(sys.argv[2])

    with input_file.open(encoding="utf-8") as f:
        openapi: JsonDict = json.load(f)

    brand_map = collect_brand_map(Path("."), load_policy())
    schema_count, parameter_count = inject_brand_tags(openapi, brand_map)

    with output_file.open("w", encoding="utf-8") as f:
        json.dump(openapi, f, indent=2)
        f.write("\n")

    print(f"✅ Injected x-brand into {schema_count} schema properties and {parameter_count} operation parameters")
    return 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
