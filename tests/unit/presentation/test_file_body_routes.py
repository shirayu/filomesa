"""The declared file-body routes must be exactly the routes that read an uploaded file."""

import importlib
import inspect

from fastapi import FastAPI, UploadFile

from filomesa.presentation.config_factory import create_api_routing_config
from filomesa.presentation.file_body_routes import FILE_BODY_PATHS
from filomesa.presentation.route_composition_contract import EffectiveRouteSpec
from filomesa.presentation.router_registry import register_all_routers


def test_declared_file_body_paths_are_the_reviewed_literals() -> None:
    assert FILE_BODY_PATHS == {
        "/api/media/uploads",
        "/api/sessions/import/zip",
        "/api/sessions/import/zip/temporary",
    }
    assert create_api_routing_config().file_body_paths == FILE_BODY_PATHS


def test_every_route_that_receives_a_file_is_declared() -> None:
    manifest = register_all_routers(FastAPI()).manifest

    upload_paths = {route.matcher.path_template for route in manifest.routes if _endpoint_reads_upload(route)}

    assert upload_paths == FILE_BODY_PATHS


def _endpoint_reads_upload(route: EffectiveRouteSpec) -> bool:
    endpoint = getattr(importlib.import_module(route.endpoint_module), route.endpoint_name, None)
    if endpoint is None:
        return False
    return any(
        parameter.annotation is UploadFile
        or (isinstance(parameter.annotation, str) and parameter.annotation.startswith("UploadFile"))
        for parameter in inspect.signature(endpoint).parameters.values()
    )
