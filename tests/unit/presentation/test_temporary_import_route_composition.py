"""The temporary ZIP import route remains part of the closed route composition."""

import json
from pathlib import Path

from filomesa.presentation.app_factory import create_schema_app


def test_temporary_zip_import_route_matches_independent_contract_fixture() -> None:
    fixture_path = Path("tests/fixtures/runtime-route-composition.json")
    fixture = json.loads(fixture_path.read_text(encoding="utf-8"))
    manifest = create_schema_app().state.route_composition_manifest
    route = next(row for row in manifest.routes if row.endpoint_name == "import_chat_session_zip_temporary")
    expected = fixture["temporary_zip_import_route"]

    assert route.registration_id.value == expected["registration_id"]
    assert route.matcher.path_template == expected["path"]
    assert list(route.methods) == expected["methods"]
    assert route.runtime_endpoint_id.value == expected["runtime_endpoint_id"]
