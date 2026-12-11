import os
import stat as stat_module
from collections.abc import Awaitable, Callable
from email.utils import parsedate_to_datetime
from http import HTTPStatus
from pathlib import Path, PurePosixPath

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response
from starlette.staticfiles import StaticFiles

from filomesa.infrastructure.config.app_config import StaticFilePaths
from filomesa.infrastructure.config.routing_config import APIRoutingConfig
from filomesa.infrastructure.config.settings import Settings
from filomesa.infrastructure.middleware.security_headers import apply_security_headers

_HTML_CACHE_CONTROL = "no-cache"
_HASHED_ASSET_CACHE_CONTROL = "public, max-age=31536000, immutable"
_FIXED_ASSET_CACHE_CONTROL = "public, max-age=86400"


def _cache_control_for_file(file_path: Path) -> str:
    """Return the reuse policy for an HTML document, Vite-hashed asset, or fixed-name file."""
    if file_path.suffix.lower() == ".html":
        return _HTML_CACHE_CONTROL
    name_token = file_path.stem.rsplit("-", 1)[-1]
    is_hash_token = len(name_token) >= 8 and all(
        character.isascii() and (character.isalnum() or character in "_-") for character in name_token
    )
    if file_path.parent.name in {"assets", "shiki"} and is_hash_token:
        return _HASHED_ASSET_CACHE_CONTROL
    return _FIXED_ASSET_CACHE_CONTROL


def _etag_matches(if_none_match: str, etag: str) -> bool:
    """RFC 7232 section 2.3.2 strong comparison against a comma-separated If-None-Match list."""
    if if_none_match.strip() == "*":
        return True
    for candidate in if_none_match.split(","):
        candidate = candidate.strip()
        if candidate.startswith("W/"):
            # Weak validators never satisfy a strong comparison.
            continue
        if candidate == etag:
            return True
    return False


def _not_modified_since(if_modified_since: str, last_modified: str) -> bool:
    try:
        requested = parsedate_to_datetime(if_modified_since)
        actual = parsedate_to_datetime(last_modified)
    except TypeError, ValueError:
        return False
    return actual <= requested


def _is_not_modified(request: Request, etag: str, last_modified: str) -> bool:
    """RFC 7232 section 3.3: If-None-Match takes precedence over If-Modified-Since."""
    if_none_match = request.headers.get("if-none-match")
    if if_none_match is not None:
        return _etag_matches(if_none_match, etag)

    if_modified_since = request.headers.get("if-modified-since")
    if if_modified_since is not None:
        return _not_modified_since(if_modified_since, last_modified)

    return False


def _file_response_or_304(request: Request, file_path: Path) -> Response:
    """Build a FileResponse for `file_path`, or a 304 Not Modified if the request's
    validators (If-None-Match / If-Modified-Since) match the file's current ETag/Last-Modified."""
    response = FileResponse(str(file_path))
    response.headers["cache-control"] = _cache_control_for_file(file_path)
    stat_result = os.stat(file_path)
    response.set_stat_headers(stat_result)

    etag = response.headers["etag"]
    last_modified = response.headers["last-modified"]

    if _is_not_modified(request, etag, last_modified):
        not_modified = Response(status_code=HTTPStatus.NOT_MODIFIED)
        not_modified.headers["etag"] = etag
        not_modified.headers["last-modified"] = last_modified
        not_modified.headers["cache-control"] = _cache_control_for_file(file_path)
        return not_modified

    return response


def _add_security_headers(response: Response, settings: Settings, enable_docs: bool = False) -> None:
    """Add security headers to response."""
    apply_security_headers(
        response.headers,
        settings.security_headers,
        enable_docs=enable_docs,
    )


# Removed old _is_fastapi_path function - now using APIRoutingConfig.is_api_path


def add_static_file_routes(
    register_route: Callable[..., None],
    settings: Settings,
    static_file_paths: StaticFilePaths,
    api_routing_config: APIRoutingConfig,
    enable_docs: bool = False,
) -> None:
    """Add static file routes to FastAPI application."""
    static_dir = static_file_paths.dist_dir
    if not static_dir.exists():
        return

    # Serve common static files
    static_file_configs = [
        (api_routing_config.favicon_endpoint, static_dir / "favicon.ico", "Favicon not found"),
        (api_routing_config.robots_endpoint, static_dir / "robots.txt", "Robots.txt not found"),
        (api_routing_config.manifest_endpoint, static_file_paths.manifest_json, "Manifest not found"),
    ]

    for endpoint, file_path, error_message in static_file_configs:

        def create_static_handler(resolved_path: Path, error_msg: str):
            async def handler(request: Request):
                if resolved_path.exists():
                    response = _file_response_or_304(request, resolved_path)
                    _add_security_headers(response, settings, enable_docs)
                    return response
                raise HTTPException(status_code=HTTPStatus.NOT_FOUND, detail=error_msg)

            return handler

        register_route(endpoint, create_static_handler(file_path, error_message), methods=["GET"])


def add_spa_middleware(
    app: FastAPI,
    settings: Settings,
    static_file_paths: StaticFilePaths,
    api_routing_config: APIRoutingConfig,
    enable_docs: bool = False,
) -> None:
    """Add SPA routing middleware to FastAPI application."""
    static_dir = static_file_paths.dist_dir
    if not static_dir.exists():
        return
    dispatch = _build_spa_dispatch(
        settings=settings,
        static_files=StaticFiles(directory=static_dir),
        static_file_paths=static_file_paths,
        api_routing_config=api_routing_config,
        enable_docs=enable_docs,
    )
    app.add_middleware(BaseHTTPMiddleware, dispatch=dispatch)


def _resolve_static_file_path(static_files: StaticFiles, request_path: str) -> Path | None:
    """Resolve `request_path` to a file under the served directory, or None if it doesn't exist
    or would escape that directory.

    Delegates to Starlette's own `StaticFiles.get_path`/`lookup_path`, which normalize `..`
    segments and verify containment via `os.path.commonpath` - the same traversal defense
    Starlette applies when `StaticFiles` is mounted directly, instead of reimplementing it here.
    """
    if "\x00" in request_path:
        return None
    route_path = str(PurePosixPath(*request_path.split("/")))
    full_path, stat_result = static_files.lookup_path(route_path)
    if not full_path or stat_result is None or not stat_module.S_ISREG(stat_result.st_mode):
        return None
    return Path(full_path)


def _build_spa_dispatch(
    *,
    settings: Settings,
    static_files: StaticFiles,
    static_file_paths: StaticFilePaths,
    api_routing_config: APIRoutingConfig,
    enable_docs: bool,
) -> Callable[[Request, Callable[[Request], Awaitable[Response]]], Awaitable[Response]]:
    async def dispatch(request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
        if request.method == "GET" and not api_routing_config.is_api_path(request.url.path):
            static_file_path = _resolve_static_file_path(static_files, request.url.path)
            if static_file_path is not None:
                response = _file_response_or_304(request, static_file_path)
                _add_security_headers(response, settings, enable_docs)
                return response

            index_path = static_file_paths.index_html
            if index_path.exists():
                response = _file_response_or_304(request, index_path)
                _add_security_headers(response, settings, enable_docs)
                return response

        return await call_next(request)

    return dispatch
