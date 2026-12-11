"""Tests for inject-brand-tags script."""

import json
import sys
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from typing import Any

import pytest

from tests.factories import validate_json_array, validate_json_object

script_path = Path(__file__).parent.parent.parent.parent / "scripts" / "generate" / "openapi" / "inject_brand_tags.py"
spec = spec_from_file_location("inject_brand_tags", script_path)
assert spec is not None
assert spec.loader is not None
inject_brand_tags_module = module_from_spec(spec)
spec.loader.exec_module(inject_brand_tags_module)
main = inject_brand_tags_module.main
inject_brand_tags = inject_brand_tags_module.inject_brand_tags


def test_inject_brand_tags_tags_plain_nullable_and_array_schema_properties() -> None:
    openapi: dict[str, Any] = {
        "components": {
            "schemas": {
                "ChatSessionResponse": {
                    "properties": {
                        "id": {"type": "string", "format": "uuid"},
                        "user_id": {
                            "anyOf": [{"type": "string", "format": "uuid"}, {"type": "null"}],
                        },
                        "title": {"type": "string"},
                    }
                },
                "MediaDeleteRequest": {
                    "properties": {
                        "media_asset_ids": {"type": "array", "items": {"type": "string", "format": "uuid"}},
                    }
                },
            }
        },
        "paths": {},
    }
    brand_map = {
        "ChatSessionResponse.id": "SessionId",
        "ChatSessionResponse.user_id": "UserId",
        "MediaDeleteRequest.media_asset_ids": "MediaAssetId",
    }

    schema_count, parameter_count = inject_brand_tags(openapi, brand_map)

    schemas = validate_json_object(validate_json_object(openapi["components"])["schemas"])
    session = validate_json_object(validate_json_object(schemas["ChatSessionResponse"])["properties"])
    media = validate_json_object(validate_json_object(schemas["MediaDeleteRequest"])["properties"])

    assert schema_count == 3
    assert parameter_count == 0
    assert validate_json_object(session["id"])["x-brand"] == "SessionId"
    assert (
        validate_json_object(validate_json_array(validate_json_object(session["user_id"])["anyOf"])[0])["x-brand"]
        == "UserId"
    )
    assert "x-brand" not in session["title"]
    assert validate_json_object(validate_json_object(media["media_asset_ids"])["items"])["x-brand"] == "MediaAssetId"


def test_inject_brand_tags_tags_input_output_schema_variants() -> None:
    openapi: dict[str, Any] = {
        "components": {
            "schemas": {
                "WorkflowDefinitionInput": {"properties": {"id": {"type": "string", "format": "uuid"}}},
                "WorkflowDefinitionOutput": {"properties": {"id": {"type": "string", "format": "uuid"}}},
            }
        },
        "paths": {},
    }
    brand_map = {"WorkflowDefinition.id": "WorkflowId"}

    schema_count, parameter_count = inject_brand_tags(openapi, brand_map)

    schemas = validate_json_object(validate_json_object(openapi["components"])["schemas"])
    input_properties = validate_json_object(validate_json_object(schemas["WorkflowDefinitionInput"])["properties"])
    output_properties = validate_json_object(validate_json_object(schemas["WorkflowDefinitionOutput"])["properties"])
    assert schema_count == 2
    assert parameter_count == 0
    assert input_properties["id"]["x-brand"] == "WorkflowId"
    assert output_properties["id"]["x-brand"] == "WorkflowId"


def test_inject_brand_tags_tags_dash_separated_input_output_schema_variants() -> None:
    # FastAPI emits `Model-Input` / `Model-Output` component names when one Pydantic
    # model is used in both request and response positions; the brand map still keys
    # on the plain model class name.
    openapi: dict[str, Any] = {
        "components": {
            "schemas": {
                "GenerationTelemetry-Input": {"properties": {"time_to_first_token_ms": {"type": "integer"}}},
                "GenerationTelemetry-Output": {"properties": {"time_to_first_token_ms": {"type": "integer"}}},
            }
        },
        "paths": {},
    }
    brand_map = {"GenerationTelemetry.time_to_first_token_ms": "DurationMilliseconds"}

    schema_count, parameter_count = inject_brand_tags(openapi, brand_map)

    schemas = validate_json_object(validate_json_object(openapi["components"])["schemas"])
    input_properties = validate_json_object(validate_json_object(schemas["GenerationTelemetry-Input"])["properties"])
    output_properties = validate_json_object(validate_json_object(schemas["GenerationTelemetry-Output"])["properties"])
    assert schema_count == 2
    assert parameter_count == 0
    assert input_properties["time_to_first_token_ms"]["x-brand"] == "DurationMilliseconds"
    assert output_properties["time_to_first_token_ms"]["x-brand"] == "DurationMilliseconds"


def test_inject_brand_tags_matches_openapi_acronym_casing() -> None:
    openapi: dict[str, Any] = {
        "components": {
            "schemas": {"LlmProviderSettingsResponse": {"properties": {"timeout_seconds": {"type": "integer"}}}}
        }
    }
    brand_map = {"LLMProviderSettingsResponse.timeout_seconds": "DurationSeconds"}

    schema_count, _ = inject_brand_tags(openapi, brand_map)

    properties = validate_json_object(
        validate_json_object(validate_json_object(openapi["components"])["schemas"])["LlmProviderSettingsResponse"]
    )["properties"]
    properties = validate_json_object(properties)
    assert schema_count == 1
    assert properties["timeout_seconds"]["x-brand"] == "DurationSeconds"


def test_inject_brand_tags_does_not_tag_ref_properties() -> None:
    openapi: dict[str, Any] = {
        "components": {
            "schemas": {
                "SaveChatSessionResponse": {
                    "properties": {"session": {"$ref": "#/components/schemas/ChatSessionResponse"}}
                }
            }
        },
        "paths": {},
    }
    brand_map = {"SaveChatSessionResponse.session": "SessionId"}

    schema_count, _ = inject_brand_tags(openapi, brand_map)

    schemas = validate_json_object(validate_json_object(openapi["components"])["schemas"])
    session_property = validate_json_object(validate_json_object(schemas["SaveChatSessionResponse"])["properties"])[
        "session"
    ]
    session_property = validate_json_object(session_property)
    assert schema_count == 1
    assert "x-brand" not in session_property


def test_inject_brand_tags_scopes_path_parameters_by_route_function() -> None:
    openapi: dict[str, Any] = {
        "components": {"schemas": {}},
        "paths": {
            "/api/sessions/{session_id}/messages/{message_id}": {
                "delete": {
                    "operationId": "delete_chat_message_api_sessions__session_id__messages__message_id__delete",
                    "parameters": [
                        {"name": "session_id", "in": "path", "schema": {"type": "string", "format": "uuid"}},
                        {"name": "message_id", "in": "path", "schema": {"type": "string", "format": "uuid"}},
                    ],
                }
            },
            "/api/other/{session_id}": {
                "get": {
                    "operationId": "get_other_thing_api_other__session_id__get",
                    "parameters": [
                        {"name": "session_id", "in": "path", "schema": {"type": "string", "format": "uuid"}},
                    ],
                }
            },
        },
    }
    brand_map = {
        "delete_chat_message.session_id": "SessionId",
        "delete_chat_message.message_id": "MessageId",
        "get_other_thing.session_id": "WorkflowId",
    }

    schema_count, parameter_count = inject_brand_tags(openapi, brand_map)

    paths = validate_json_object(openapi["paths"])
    delete_params = validate_json_array(
        validate_json_object(paths["/api/sessions/{session_id}/messages/{message_id}"]["delete"])["parameters"]
    )
    other_params = validate_json_array(validate_json_object(paths["/api/other/{session_id}"]["get"])["parameters"])

    assert schema_count == 0
    assert parameter_count == 3
    assert delete_params[0]["schema"]["x-brand"] == "SessionId"
    assert delete_params[1]["schema"]["x-brand"] == "MessageId"
    assert other_params[0]["schema"]["x-brand"] == "WorkflowId"


def test_inject_brand_tags_does_not_confuse_similarly_prefixed_route_functions() -> None:
    openapi: dict[str, Any] = {
        "components": {"schemas": {}},
        "paths": {
            "/users/{user_id}/settings": {
                "get": {
                    "operationId": "get_user_settings_users__user_id__settings_get",
                    "parameters": [
                        {"name": "user_id", "in": "path", "schema": {"type": "string", "format": "uuid"}},
                    ],
                }
            }
        },
    }
    # "get_user" must not match the "get_user_settings" operation just because it is a
    # textual prefix of it.
    brand_map = {"get_user.user_id": "UserId", "get_user_settings.user_id": "WorkflowId"}

    _, parameter_count = inject_brand_tags(openapi, brand_map)

    paths = validate_json_object(openapi["paths"])
    params = validate_json_array(validate_json_object(paths["/users/{user_id}/settings"]["get"])["parameters"])
    assert parameter_count == 1
    assert params[0]["schema"]["x-brand"] == "WorkflowId"


def test_inject_brand_tags_brands_query_parameters() -> None:
    openapi: dict[str, Any] = {
        "components": {"schemas": {}},
        "paths": {
            "/api/sessions/{session_id}": {
                "get": {
                    "operationId": "get_chat_history_api_sessions__session_id__get",
                    "parameters": [
                        {"name": "session_id", "in": "path", "schema": {"type": "string", "format": "uuid"}},
                        {"name": "workflow_id", "in": "query", "schema": {"type": "string", "format": "uuid"}},
                    ],
                }
            }
        },
    }
    brand_map = {"get_chat_history.session_id": "SessionId", "get_chat_history.workflow_id": "WorkflowId"}

    _, parameter_count = inject_brand_tags(openapi, brand_map)

    paths = validate_json_object(openapi["paths"])
    params = validate_json_array(validate_json_object(paths["/api/sessions/{session_id}"]["get"])["parameters"])
    assert parameter_count == 2
    assert params[0]["schema"]["x-brand"] == "SessionId"
    assert params[1]["schema"]["x-brand"] == "WorkflowId"


def test_inject_brand_tags_brands_depends_expanded_query_parameter_from_unique_model_field() -> None:
    openapi: dict[str, Any] = {
        "components": {"schemas": {}},
        "paths": {
            "/api/workflows/executions": {
                "get": {
                    "operationId": "list_workflow_execution_logs_api_workflows_executions_get",
                    "parameters": [
                        {"name": "run_id", "in": "query", "schema": {"anyOf": [{"type": "string"}, {"type": "null"}]}},
                    ],
                }
            }
        },
    }
    brand_map = {"ListWorkflowExecutionLogsRequest.run_id": "WorkflowRunId"}

    _, parameter_count = inject_brand_tags(openapi, brand_map)

    paths = validate_json_object(openapi["paths"])
    params = validate_json_array(validate_json_object(paths["/api/workflows/executions"]["get"])["parameters"])
    assert parameter_count == 1
    parameter = validate_json_object(params[0])
    schema = validate_json_object(parameter["schema"])
    assert validate_json_object(validate_json_array(schema["anyOf"])[0])["x-brand"] == "WorkflowRunId"


def test_inject_brand_tags_does_not_guess_ambiguous_depends_expanded_query_parameter() -> None:
    openapi: dict[str, Any] = {
        "components": {"schemas": {}},
        "paths": {
            "/api/ambiguous": {
                "get": {
                    "operationId": "list_ambiguous_api_ambiguous_get",
                    "parameters": [{"name": "id", "in": "query", "schema": {"type": "string"}}],
                }
            }
        },
    }
    brand_map = {"FirstRequest.id": "SessionId", "SecondRequest.id": "WorkflowId"}

    _, parameter_count = inject_brand_tags(openapi, brand_map)

    paths = validate_json_object(openapi["paths"])
    params = validate_json_array(validate_json_object(paths["/api/ambiguous"]["get"])["parameters"])
    assert parameter_count == 0
    assert "x-brand" not in params[0]["schema"]


def test_main_writes_branded_schema(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    openapi = {
        "components": {
            "schemas": {"ChatSessionResponse": {"properties": {"id": {"type": "string", "format": "uuid"}}}}
        },
        "paths": {},
    }
    input_file = tmp_path / "openapi.json"
    output_file = tmp_path / "openapi.branded.json"
    input_file.write_text(json.dumps(openapi))

    monkeypatch.setattr(sys, "argv", ["inject-brand-tags.py", str(input_file), str(output_file)])

    result = main()

    assert result == 0
    branded = validate_json_object(json.loads(output_file.read_text()))
    schemas = validate_json_object(validate_json_object(branded["components"])["schemas"])
    properties = validate_json_object(validate_json_object(schemas["ChatSessionResponse"])["properties"])
    assert validate_json_object(properties["id"])["x-brand"] == "SessionId"


def test_main_invalid_args(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    monkeypatch.setattr(sys, "argv", ["inject-brand-tags.py"])

    result = main()
    captured = capsys.readouterr()

    assert result == 1
    assert "Usage:" in captured.out
