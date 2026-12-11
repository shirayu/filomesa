"""Cross-checks the live model lease API against the independent contract fixture.

The fixture in tests/fixtures/model_lease/api-contract.json is a hand-authored oracle
distinct from the implementation: it is not derived from the router or schemas under
test. This proves the running OpenAPI surface and the AppException-to-HTTP-status
mapping still match the independent model-lease API fixture, instead of only
checking that the implementation agrees with itself.
"""

import json
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI

from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.model_lease import ModelLeaseErrorKind
from filomesa.infrastructure.error_handlers import get_http_status_code
from filomesa.presentation.api.model_lease import router as model_lease_router
from filomesa.usecase.model_lease import _raise_lease_error  # pyright: ignore[reportPrivateUsage]

_FIXTURE_PATH = Path(__file__).parents[3] / "fixtures" / "model_lease" / "api-contract.json"


def _load_contract() -> dict[str, Any]:
    return json.loads(_FIXTURE_PATH.read_text(encoding="utf-8"))


def _openapi_schema() -> dict[str, Any]:
    app = FastAPI(docs_url=None, redoc_url=None)
    app.include_router(model_lease_router)
    return app.openapi()


def test_every_contract_operation_exists_with_matching_method_and_path() -> None:
    contract = _load_contract()
    schema = _openapi_schema()

    for operation in contract["operations"]:
        path_item = schema["paths"].get(operation["path"])
        assert path_item is not None, f"missing path {operation['path']}"
        assert operation["method"].lower() in path_item, f"missing {operation['method']} on {operation['path']}"


def test_acquire_request_schema_has_exactly_the_contract_fields() -> None:
    contract = _load_contract()
    schema = _openapi_schema()
    acquire = next(op for op in contract["operations"] if op["operation"] == "acquire")
    request_schema = schema["components"]["schemas"]["AcquireModelLeaseRequest"]

    assert set(request_schema["properties"]) == set(acquire["request_fields"])
    assert request_schema.get("additionalProperties") is False


def test_response_schemas_have_exactly_the_contract_fields() -> None:
    contract = _load_contract()
    schema = _openapi_schema()
    response_schema_names = {
        "list": "ListModelLeasesResponse",
        "acquire": "ModelLeaseResponse",
        "renew": "ModelLeaseResponse",
        "release": "ReleaseModelLeaseResponse",
        "release-all": "ReleaseAllModelLeasesResponse",
    }

    for operation in contract["operations"]:
        schema_name = response_schema_names[operation["operation"]]
        response_schema = schema["components"]["schemas"][schema_name]
        if schema_name == "ListModelLeasesResponse":
            leases_schema = schema["components"]["schemas"]["ModelLeaseResponse"]
            assert set(leases_schema["properties"]) == set(operation["response_fields"])
        else:
            assert set(response_schema["properties"]) == set(operation["response_fields"])
        assert "user_id" not in response_schema["properties"]


def test_list_contract_has_target_filter_and_nested_control_projection() -> None:
    contract = _load_contract()
    schema = _openapi_schema()
    operation = next(op for op in contract["operations"] if op["operation"] == "list")
    http_operation = schema["paths"][operation["path"]][operation["method"].lower()]
    query_param_names = {param["name"] for param in http_operation.get("parameters", []) if param["in"] == "query"}
    assert query_param_names == set(operation["query_fields"])
    list_schema = schema["components"]["schemas"]["ListModelLeasesResponse"]
    assert set(list_schema["required"]) == set(operation["required_response_fields"])
    control_schema = schema["components"]["schemas"]["ModelLeaseControlResponse"]
    assert set(control_schema["properties"]) == set(operation["required_control_fields"])
    assert set(control_schema["required"]) == set(operation["required_control_fields"])


def test_acquire_optional_recovery_revision_is_not_required() -> None:
    contract = _load_contract()
    schema = _openapi_schema()
    operation = next(op for op in contract["operations"] if op["operation"] == "acquire")
    request_schema = schema["components"]["schemas"]["AcquireModelLeaseRequest"]
    assert set(request_schema["required"]) == set(operation["required_request_fields"])


def test_renew_and_release_take_model_id_and_owner_id_as_query_params() -> None:
    contract = _load_contract()
    schema = _openapi_schema()

    for op_name in ("renew", "release"):
        operation = next(op for op in contract["operations"] if op["operation"] == op_name)
        path_item = schema["paths"][operation["path"]]
        http_operation = path_item[operation["method"].lower()]
        query_param_names = {param["name"] for param in http_operation.get("parameters", []) if param["in"] == "query"}
        assert query_param_names == set(operation["request_fields"])


def test_error_vocabulary_maps_to_the_contracted_http_status() -> None:
    contract = _load_contract()

    for kind in ModelLeaseErrorKind:
        with pytest.raises(AppException) as exc_info:
            _raise_lease_error(kind)
        actual_status = get_http_status_code(exc_info.value)
        assert actual_status == contract["error_http_status"][kind.value], (
            f"{kind.value} expected {contract['error_http_status'][kind.value]}, got {actual_status}"
        )


def test_error_vocabulary_is_closed_and_matches_fixture() -> None:
    contract = _load_contract()
    assert {kind.value for kind in ModelLeaseErrorKind} == set(contract["error_http_status"])
