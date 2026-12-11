"""Tests for scripts.check_e2e_sse_abort."""

from __future__ import annotations

from pathlib import Path

import pytest

from scripts.lint.py.tests.check_e2e_sse_abort import (
    AbortPattern,
    SseRoute,
    _glob_matches,
    collect_abort_patterns,
    collect_sse_routes,
    find_uncovered_routes,
    load_api_route_constants,
    run_check,
)

# ---------------------------------------------------------------------------
# load_api_route_constants
# ---------------------------------------------------------------------------


def test_load_api_route_constants_extracts_string_values(tmp_path: Path) -> None:
    f = tmp_path / "constants.py"
    f.write_text(
        """
class APIRoute:
    MODELS_STREAM = "/models/stream"
    OTHER = "/other"
""".strip(),
        encoding="utf-8",
    )
    result = load_api_route_constants(f)
    assert result["APIRoute.MODELS_STREAM"] == "/models/stream"
    assert result["MODELS_STREAM"] == "/models/stream"
    assert result["OTHER"] == "/other"


def test_load_api_route_constants_missing_file(tmp_path: Path) -> None:
    assert load_api_route_constants(tmp_path / "no_such.py") == {}


# ---------------------------------------------------------------------------
# collect_sse_routes
# ---------------------------------------------------------------------------


def _make_api_file(tmp_path: Path, name: str, content: str) -> Path:
    p = tmp_path / name
    p.write_text(content.strip(), encoding="utf-8")
    return p


def test_collect_sse_routes_detects_streaming_response(tmp_path: Path) -> None:
    _make_api_file(
        tmp_path,
        "models.py",
        """
from fastapi import APIRouter
from fastapi.responses import StreamingResponse

router = APIRouter(prefix="/api")

@router.get("/models/stream")
async def stream_models():
    return StreamingResponse(gen(), media_type="text/event-stream")
""",
    )
    routes = collect_sse_routes(tmp_path, {})
    assert len(routes) == 1
    assert routes[0].path == "/api/models/stream"


def test_collect_sse_routes_ignores_non_sse_response(tmp_path: Path) -> None:
    _make_api_file(
        tmp_path,
        "models.py",
        """
from fastapi import APIRouter
from fastapi.responses import JSONResponse

router = APIRouter(prefix="/api")

@router.get("/models")
async def list_models():
    return JSONResponse({"models": []})
""",
    )
    routes = collect_sse_routes(tmp_path, {})
    assert routes == []


def test_collect_sse_routes_respects_allow_annotation_with_reason(tmp_path: Path) -> None:
    _make_api_file(
        tmp_path,
        "chat.py",
        """
from fastapi import APIRouter
from fastapi.responses import StreamingResponse

router = APIRouter(prefix="/api")

@router.post("/chat/completions")
async def chat_completions():  # lint: allow-e2e-sse-no-abort - e2e tests rely on this stream
    return StreamingResponse(gen(), media_type="text/event-stream")
""",
    )
    routes = collect_sse_routes(tmp_path, {})
    assert routes == []


def test_collect_sse_routes_does_not_skip_annotation_without_reason(tmp_path: Path) -> None:
    _make_api_file(
        tmp_path,
        "chat.py",
        """
from fastapi import APIRouter
from fastapi.responses import StreamingResponse

router = APIRouter(prefix="/api")

@router.post("/chat/completions")
async def chat_completions():  # lint: allow-e2e-sse-no-abort
    return StreamingResponse(gen(), media_type="text/event-stream")
""",
    )
    routes = collect_sse_routes(tmp_path, {})
    assert len(routes) == 1


def test_collect_sse_routes_resolves_constant_path(tmp_path: Path) -> None:
    _make_api_file(
        tmp_path,
        "models.py",
        """
from fastapi import APIRouter
from fastapi.responses import StreamingResponse

router = APIRouter(prefix="/api")

@router.get(MODELS_STREAM)
async def stream_models():
    return StreamingResponse(gen(), media_type="text/event-stream")
""",
    )
    constants = {"MODELS_STREAM": "/models/stream"}
    routes = collect_sse_routes(tmp_path, constants)
    assert len(routes) == 1
    assert routes[0].path == "/api/models/stream"


def test_collect_sse_routes_prefix_from_api_prefix_constant(tmp_path: Path) -> None:
    constants = {"API": "/api", "APIPrefix.API": "/api", "STREAM": "/items/stream"}
    _make_api_file(
        tmp_path,
        "items.py",
        """
from fastapi import APIRouter
from fastapi.responses import StreamingResponse

router = APIRouter(prefix=API)

@router.get("/items/stream")
async def stream_items():
    return StreamingResponse(gen(), media_type="text/event-stream")
""",
    )
    routes = collect_sse_routes(tmp_path, constants)
    assert routes[0].path == "/api/items/stream"


# ---------------------------------------------------------------------------
# collect_abort_patterns
# ---------------------------------------------------------------------------


def test_collect_abort_patterns_detects_named_handler(tmp_path: Path) -> None:
    f = tmp_path / "conftest.py"
    f.write_text(
        """
def _abort_sse(route):
    route.abort()

async def page(page):
    page.route("**/api/models/stream", _abort_sse)
    yield page
""".strip(),
        encoding="utf-8",
    )
    patterns = collect_abort_patterns(f)
    assert len(patterns) == 1
    assert patterns[0].glob == "**/api/models/stream"


def test_collect_abort_patterns_detects_lambda_handler(tmp_path: Path) -> None:
    f = tmp_path / "conftest.py"
    f.write_text(
        """
async def page(page):
    page.route("**/api/models/stream", lambda r: r.abort())
    yield page
""".strip(),
        encoding="utf-8",
    )
    patterns = collect_abort_patterns(f)
    assert len(patterns) == 1
    assert patterns[0].glob == "**/api/models/stream"


def test_collect_abort_patterns_ignores_non_abort_handler(tmp_path: Path) -> None:
    f = tmp_path / "conftest.py"
    f.write_text(
        """
def _fulfill(route):
    route.fulfill(status=200)

async def page(page):
    page.route("**/api/models/stream", _fulfill)
    yield page
""".strip(),
        encoding="utf-8",
    )
    patterns = collect_abort_patterns(f)
    assert patterns == []


def test_collect_abort_patterns_missing_file(tmp_path: Path) -> None:
    assert collect_abort_patterns(tmp_path / "no_such_conftest.py") == []


# ---------------------------------------------------------------------------
# _glob_matches
# ---------------------------------------------------------------------------


def test_glob_matches_wildcard_prefix() -> None:
    assert _glob_matches("**/api/models/stream", "/api/models/stream") is True


def test_glob_matches_exact() -> None:
    assert _glob_matches("/api/models/stream", "/api/models/stream") is True


def test_glob_matches_no_match() -> None:
    assert _glob_matches("**/api/other", "/api/models/stream") is False


def test_glob_matches_wildcard_segment() -> None:
    assert _glob_matches("**/sessions/*/messages", "/sessions/{session_id}/messages") is True


# ---------------------------------------------------------------------------
# find_uncovered_routes
# ---------------------------------------------------------------------------


def test_find_uncovered_routes_all_covered() -> None:
    routes = [SseRoute(path="/api/models/stream", file=Path("models.py"), line=10)]
    patterns = [AbortPattern(glob="**/api/models/stream", line=5)]
    assert find_uncovered_routes(routes, patterns) == []


def test_find_uncovered_routes_missing_pattern() -> None:
    routes = [SseRoute(path="/api/models/stream", file=Path("models.py"), line=10)]
    patterns: list[AbortPattern] = []
    uncovered = find_uncovered_routes(routes, patterns)
    assert len(uncovered) == 1
    assert uncovered[0].path == "/api/models/stream"


def test_find_uncovered_routes_partial_coverage() -> None:
    routes = [
        SseRoute(path="/api/models/stream", file=Path("models.py"), line=10),
        SseRoute(path="/api/events/stream", file=Path("events.py"), line=20),
    ]
    patterns = [AbortPattern(glob="**/api/models/stream", line=5)]
    uncovered = find_uncovered_routes(routes, patterns)
    assert len(uncovered) == 1
    assert uncovered[0].path == "/api/events/stream"


# ---------------------------------------------------------------------------
# run_check (integration – uses real repo files)
# ---------------------------------------------------------------------------


def test_run_check_passes_on_current_repo() -> None:
    issues = run_check()
    assert issues == [], "\n".join(issues)


def test_run_check_detects_uncovered_sse(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    api_dir = tmp_path / "api"
    api_dir.mkdir()
    (api_dir / "models.py").write_text(
        """
from fastapi import APIRouter
from fastapi.responses import StreamingResponse

router = APIRouter(prefix="/api")

@router.get("/models/stream")
async def stream_models():
    return StreamingResponse(gen(), media_type="text/event-stream")
""".strip(),
        encoding="utf-8",
    )
    conftest = tmp_path / "conftest.py"
    conftest.write_text("# no abort routes\n", encoding="utf-8")

    import scripts.lint.py.tests.check_e2e_sse_abort as mod

    monkeypatch.setattr(mod, "API_DIR", api_dir)
    monkeypatch.setattr(mod, "E2E_CONFTEST", conftest)
    monkeypatch.setattr(mod, "CONSTANTS_FILE", tmp_path / "no_constants.py")

    issues = mod.run_check()
    assert len(issues) == 1
    assert "/models/stream" in issues[0]
    assert "allow-e2e-sse-no-abort" in issues[0]
