"""Workflow preset route contract tests."""

import json
from pathlib import Path

from filomesa.presentation.app_factory import create_schema_app


def test_update_route_matches_independent_contract() -> None:
    fixture = json.loads(Path("tests/fixtures/runtime-route-composition.json").read_text(encoding="utf-8"))
    routes = create_schema_app().state.route_composition_manifest.routes
    route = next(route for route in routes if route.endpoint_name == "update_workflow_preset")

    assert route.registration_id == fixture["workflow_preset_update_route"]["registration_id"]
    assert route.matcher.path_template == fixture["workflow_preset_update_route"]["path"]
    assert [method.value for method in route.methods] == fixture["workflow_preset_update_route"]["methods"]
