"""Per-route request body cap: file routes keep the large cap, every other route gets the small default."""

from types import SimpleNamespace
from typing import Any

import pytest
from starlette.types import Scope

from filomesa.infrastructure.server.middleware import build_request_body_limit

_MIB = 1024 * 1024
_FILE_PATHS = frozenset({"/api/media/uploads", "/api/sessions/import/zip"})


def _scope(path: str, archive_bytes: int) -> Scope:
    settings = SimpleNamespace(export=SimpleNamespace(zip_import_max_archive_bytes=archive_bytes))
    app: Any = SimpleNamespace(state=SimpleNamespace(settings=settings))
    return {"type": "http", "path": path, "app": app}


@pytest.mark.parametrize("path", ["/api/media/uploads", "/api/sessions/import/zip"])
def test_file_route_keeps_the_large_cap(path: str) -> None:
    limit = build_request_body_limit(_FILE_PATHS)

    assert limit(_scope(path, 100 * _MIB)) == 101 * _MIB


@pytest.mark.parametrize("path", ["/api/sessions", "/auth/login", "/api/media/uploads/extra", "/api/unknown"])
def test_other_route_gets_the_default_cap(path: str) -> None:
    limit = build_request_body_limit(_FILE_PATHS)

    assert limit(_scope(path, 100 * _MIB)) == 16 * _MIB


def test_raising_the_archive_limit_does_not_raise_the_default_cap() -> None:
    limit = build_request_body_limit(_FILE_PATHS)

    assert limit(_scope("/api/sessions", 1000 * _MIB)) == 16 * _MIB
    assert limit(_scope("/api/sessions/import/zip", 1000 * _MIB)) == 1001 * _MIB


def test_no_declared_file_route_means_default_cap_everywhere() -> None:
    limit = build_request_body_limit(frozenset())

    assert limit(_scope("/api/media/uploads", 100 * _MIB)) == 16 * _MIB
