"""Contract checks for the hand-authored llama-swap readback fixtures."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

_FIXTURE_DIR = Path("tests/fixtures/llama_swap_config_readback")
_MANIFEST_PATH = _FIXTURE_DIR / "manifest.json"


def _load_json(name: str) -> dict[str, Any]:
    return json.loads((_FIXTURE_DIR / name).read_text(encoding="utf-8"))


def test_version_matrix_records_the_minimum_release_and_reference() -> None:
    manifest = _load_json("manifest.json")

    expected = [
        ("v263", "e33e97bb36e1efb4572d135e3f9811744d1ac592", "unavailable"),
        ("v264", "a025e0373addc2cd76e77a5064d60c517f05dcf8", "query"),
    ]

    actual = [(item["release"], item["commit"], item["config_readback"]) for item in manifest["version_matrix"]]
    assert actual == expected
    assert manifest["feature_commits"] == {"mcp_endpoint_and_config_tool": "6ffd67fdf2d935e1c564cd8c52078164e46327ab"}


def test_version_probe_source_identity_matches_independent_fixture_expectations() -> None:
    fixture = _load_json("v264-query.json")

    assert fixture["_meta"]["source_repo_commit"] == "a025e0373addc2cd76e77a5064d60c517f05dcf8"
    assert fixture["version_probe"]["response"]["body"]["commit"] == "a025e0373addc2cd76e77a5064d60c517f05dcf8"


def test_fixture_inventory_is_closed() -> None:
    manifest = _load_json("manifest.json")

    expected_files = {"v264-query.json", "unavailable.json"}
    assert set(manifest["fixture_files"]) == expected_files
    assert {_path.name for _path in _FIXTURE_DIR.glob("*.json")} == expected_files | {"manifest.json"}


def test_mcp_protocol_contract_is_literal_and_version_neutral() -> None:
    manifest = _load_json("manifest.json")
    protocol = manifest["protocol_contract"]

    assert protocol["endpoint"] == "/api/mcp"
    assert protocol["method"] == "POST"
    assert protocol["protocol_version"] == "2026-07-28"
    assert protocol["required_headers"] == {
        "Mcp-Protocol-Version": "2026-07-28",
        "Mcp-Method": "must_equal_json_rpc_method",
        "Mcp-Name": "must_equal_tools_call_params_name",
    }
    assert "tools_list_body" not in protocol
    assert protocol["tools_call_body"]["params"]["name"] == "config__get_config"
    assert protocol["protocol_error_http_status"] == 200


def test_query_fixture_preserves_false_and_null_omission_semantics() -> None:
    fixture = _load_json("v264-query.json")
    request = fixture["readback_call"]["request"]
    query = request["body"]["params"]["arguments"]["query"]

    assert query == (
        "{healthCheckTimeout: .healthCheckTimeout, sendLoadingState: .sendLoadingState, "
        "models: (.models | to_entries | map({id: .key, sendLoadingState: .value.sendLoadingState}))}"
    )
    assert fixture["readback_call"]["expected"] == {
        "status": "available",
        "version": "v264",
        "health_check_timeout": {"state": "explicit", "seconds": 500},
        "global_send_loading_state": {"state": "explicit", "value": True},
        "models": {
            "qwen3": {"state": "explicit", "value": False},
            "mistral": {
                "state": "inherited",
                "value": True,
                "source": "global_send_loading_state",
            },
        },
    }
    assert fixture["query_contract"] == {
        "preserve_false": True,
        "null_means": ["omitted_or_default"],
        "query_is_narrow": True,
        "raw_config_public": False,
    }


def test_unavailable_fixture_closes_failure_and_non_effect_vocabulary() -> None:
    fixture = _load_json("unavailable.json")
    expected_reasons = [
        "unsupported_version",
        "mcp_not_found",
        "auth_unauthorized",
        "auth_forbidden",
        "timeout",
        "malformed_result",
        "schema_unknown",
    ]
    assert [case["expected"]["reason"] for case in fixture["cases"]] == expected_reasons
    assert all(case["expected"]["status"] == "unavailable" for case in fixture["cases"])
    assert all(case["expected"]["existing_chat_behavior"] == "unchanged" for case in fixture["cases"])
    assert all(case["expected"]["existing_provider_crud_behavior"] == "unchanged" for case in fixture["cases"])
    assert fixture["non_effect_surface"] == [
        "chat_completion",
        "provider_create",
        "provider_update",
        "provider_delete",
        "provider_model_discovery",
        "provider_runtime_status",
    ]


def test_management_inventory_records_auth_timeout_and_failure_owner() -> None:
    manifest = _load_json("manifest.json")
    actual = [
        (
            item["call"],
            item["method"],
            item["path"],
            item["auth_current"],
            item["auth_target"],
            item["auth_target_owner"],
            item["failure"],
        )
        for item in manifest["management_call_inventory"]
    ]
    expected = [
        (
            "get_model_state",
            "GET",
            "/running",
            "not_sent_by_model_manager",
            "same_provider_bearer_key_when_configured",
            "task_01_02",
            "return_none_and_continue_chat",
        ),
        (
            "stream_model_status",
            "GET",
            "/api/events",
            "not_sent_by_model_manager",
            "same_provider_bearer_key_when_configured",
            "task_01_02",
            "yield_empty_update_then_reconnect",
        ),
        (
            "load_model",
            "GET",
            "/upstream/{provider_model_id}/",
            "not_sent_by_model_manager",
            "same_provider_bearer_key_when_configured",
            "task_01_02",
            "raise_MODEL_LOAD_ERROR",
        ),
        (
            "unload_model",
            "POST",
            "/api/models/unload/{provider_model_id}",
            "not_sent_by_model_manager",
            "same_provider_bearer_key_when_configured",
            "task_01_02",
            "raise_MODEL_UNLOAD_ERROR",
        ),
        (
            "get_performance_stats",
            "GET",
            "/api/performance",
            "not_sent_by_model_manager",
            "same_provider_bearer_key_when_configured",
            "task_01_02",
            "return_none_without_affecting_chat_or_crud",
        ),
        (
            "get_config_readback",
            "POST",
            "/api/mcp",
            "not_sent_by_model_manager",
            "same_provider_bearer_key_when_configured",
            "task_01_02",
            "return_typed_unavailable_without_affecting_chat_or_crud",
        ),
    ]
    assert actual == expected
    assert all(item["auth_current"] == "not_sent_by_model_manager" for item in manifest["management_call_inventory"])
    assert all(
        item["auth_target"] == "same_provider_bearer_key_when_configured"
        for item in manifest["management_call_inventory"]
    )
    assert all(item["auth_target_owner"] == "task_01_02" for item in manifest["management_call_inventory"])


def test_response_contract_is_narrow_and_secret_free() -> None:
    manifest = _load_json("manifest.json")
    contract = manifest["response_contract"]

    assert contract["raw_yaml_public"] is False
    assert contract["success_http_status"] == 200
    assert contract["unavailable_http_status"] == 200
    assert contract["health_check_timeout"] == {
        "value_type": "positive_integer_or_null",
        "state_values": ["explicit", "upstream_default", "unavailable"],
        "default_seconds": 120,
    }
    assert contract["global_send_loading_state"] == {
        "value_type": "boolean_or_null",
        "state_values": ["explicit", "upstream_default", "unavailable"],
        "default_value": False,
    }
    assert contract["model_send_loading_state"]["inherited_value_source"] == "global_send_loading_state"
    assert manifest["auth_contract"]["send_when_key_is_unset"] is False
    assert manifest["auth_contract"]["secret_in_public_response"] is False


def test_tool_results_do_not_contain_credentials_or_bearer_placeholders() -> None:
    fixture = _load_json("v264-query.json")
    serialized = json.dumps(fixture["readback_call"]["response"]["body"])
    for secret in ("sk-secret-example", "peer-secret-example", "<provider-api-key>"):
        assert secret not in serialized
