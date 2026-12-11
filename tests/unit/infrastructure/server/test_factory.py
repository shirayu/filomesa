"""Tests for infrastructure server factory."""

import asyncio
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest
from fastapi import FastAPI, Request, UploadFile
from fastapi.routing import APIRoute
from starlette.types import Message, Scope

from filomesa.domain.value_objects.media_asset import MediaProcessingSource
from filomesa.infrastructure.config.app_config import AppInfo, StaticFilePaths
from filomesa.infrastructure.config.routing_config import APIRoutingConfig
from filomesa.infrastructure.config.settings import (
    ApiSettings,
    CorsSettings,
    SecurityHeaderSettings,
)
from filomesa.infrastructure.server.factory import create_app
from filomesa.usecase.media.upload_media import MediaUploadResult


async def _noop_recovery_sweep_runner(app: FastAPI) -> None:
    del app


@pytest.fixture
def mock_settings() -> MagicMock:
    """Create mock settings."""
    settings = MagicMock()
    settings.api = ApiSettings(host="127.0.0.1", port=8080)
    settings.cors = CorsSettings(origins=[], credentials=True, methods=["*"], headers=["*"])
    settings.security_headers = SecurityHeaderSettings(
        x_content_type_options="nosniff",
        referrer_policy="strict-origin-when-cross-origin",
        content_security_policy="default-src 'self'",
        allow_insecure_media_http=False,
        media_delivery_origin=None,
        hsts_enabled=False,
    )
    return settings


@pytest.fixture
def app_info() -> AppInfo:
    """Create app info."""
    return AppInfo(
        title="Test App",
        description="Test Description",
        version="1.0.0",
    )


@pytest.fixture
def static_file_paths() -> StaticFilePaths:
    """Create static file paths."""
    return StaticFilePaths(
        dist_dir=Path("/nonexistent/frontend"),
        index_html=Path("/nonexistent/index.html"),
        manifest_json=Path("/nonexistent/manifest.json"),
    )


@pytest.fixture
def api_routing_config() -> APIRoutingConfig:
    """Create API routing config."""
    return APIRoutingConfig(
        auth_prefix="/auth",
        api_prefix="/api",
        favicon_endpoint="/favicon.ico",
        robots_endpoint="/robots.txt",
        manifest_endpoint="/manifest.json",
        openapi_endpoint="/openapi.json",
        docs_endpoint="/docs",
        redoc_endpoint="/redoc",
        file_body_paths=frozenset({"/api/echo-length", "/api/echo-file"}),
    )


def test_create_app_with_router_registrar(
    mock_settings: MagicMock,
    app_info: AppInfo,
    static_file_paths: StaticFilePaths,
    api_routing_config: APIRoutingConfig,
) -> None:
    """Test create_app with router_registrar callback."""
    router_called = False

    def mock_router_registrar(app: FastAPI) -> None:
        nonlocal router_called
        router_called = True
        assert isinstance(app, FastAPI)

    app = create_app(
        settings=mock_settings,
        dev_frontend_ports=[3000],
        dev_hosts=["localhost"],
        app_info=app_info,
        static_file_paths=static_file_paths,
        api_routing_config=api_routing_config,
        enable_docs=False,
        router_registrar=mock_router_registrar,
        recovery_sweep_runner=_noop_recovery_sweep_runner,
    )

    assert isinstance(app, FastAPI)
    assert router_called


def test_create_app_custom_openapi(
    mock_settings: MagicMock,
    app_info: AppInfo,
    static_file_paths: StaticFilePaths,
    api_routing_config: APIRoutingConfig,
) -> None:
    """Test custom OpenAPI schema is callable."""
    app = create_app(
        settings=mock_settings,
        dev_frontend_ports=[3000],
        dev_hosts=["localhost"],
        app_info=app_info,
        static_file_paths=static_file_paths,
        api_routing_config=api_routing_config,
        enable_docs=True,
        recovery_sweep_runner=_noop_recovery_sweep_runner,
    )

    # Call the custom openapi method to cover line 59
    openapi_schema = app.openapi()
    assert openapi_schema is not None
    assert isinstance(openapi_schema, dict)


@pytest.mark.asyncio
async def test_create_app_caps_request_body_at_effective_runtime_import_limit_plus_envelope(
    app_info: AppInfo,
    static_file_paths: StaticFilePaths,
    api_routing_config: APIRoutingConfig,
) -> None:
    """The body cap follows the live import limit and survives a runtime settings swap."""
    import httpx2 as httpx

    from tests.settings_factory import make_test_settings

    mib = 1024 * 1024
    settings = make_test_settings()
    settings.export = settings.export.model_copy(update={"zip_import_max_archive_bytes": 40 * mib})

    def register(app: FastAPI) -> None:
        @app.post("/api/echo-length")
        async def echo_length(request: Request) -> dict[str, int]:
            return {"length": len(await request.body())}

    app = create_app(
        settings=settings,
        dev_frontend_ports=[],
        dev_hosts=[],
        app_info=app_info,
        static_file_paths=static_file_paths,
        api_routing_config=api_routing_config,
        recovery_sweep_runner=_noop_recovery_sweep_runner,
        router_registrar=lambda app_: register(app_),
    )
    transport = httpx.ASGITransport(app=app)

    async def post(size: int) -> httpx.Response:
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            return await client.post("/api/echo-length", content=b"x" * size)

    # Audio (25 MiB) and the 40 MiB import limit: cap is 41 MiB, so 30 MiB passes and 41 MiB + 1 does not.
    assert (await post(30 * mib)).status_code == 200
    assert (await post(41 * mib)).status_code == 200
    rejected = await post(41 * mib + 1)
    assert rejected.status_code == 413

    # A runtime settings swap (as done by the admin settings path) moves the cap.
    app.state.settings = settings.model_copy(
        update={"export": settings.export.model_copy(update={"zip_import_max_archive_bytes": 2 * mib})}
    )
    assert (await post(26 * mib)).status_code == 200
    assert (await post(26 * mib + 1)).status_code == 413


@pytest.mark.asyncio
async def test_create_app_applies_the_default_cap_to_a_route_that_reads_no_file(
    app_info: AppInfo,
    static_file_paths: StaticFilePaths,
    api_routing_config: APIRoutingConfig,
) -> None:
    """An undeclared route is capped at the default regardless of the import limit, before any auth or parsing."""
    import httpx2 as httpx

    from tests.settings_factory import make_test_settings

    mib = 1024 * 1024
    settings = make_test_settings()
    settings.export = settings.export.model_copy(update={"zip_import_max_archive_bytes": 500 * mib})

    def register(app: FastAPI) -> None:
        @app.post("/api/json-only")
        async def json_only(request: Request) -> dict[str, int]:
            return {"length": len(await request.body())}

    app = create_app(
        settings=settings,
        dev_frontend_ports=[],
        dev_hosts=[],
        app_info=app_info,
        static_file_paths=static_file_paths,
        api_routing_config=api_routing_config,
        recovery_sweep_runner=_noop_recovery_sweep_runner,
        router_registrar=lambda app_: register(app_),
    )
    transport = httpx.ASGITransport(app=app)

    async def post(size: int) -> httpx.Response:
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            return await client.post("/api/json-only", content=b"x" * size)

    assert (await post(16 * mib)).status_code == 200
    assert (await post(16 * mib + 1)).status_code == 413
    assert (await post(50 * mib)).status_code == 413


_MIB = 1024 * 1024
_BOUNDARY = "TESTBOUNDARY"
_MULTIPART_HEADERS = {"content-type": f"multipart/form-data; boundary={_BOUNDARY}"}
# Test-owned multipart framing, written out literally rather than derived from the production allowance.
_FILE_PART_HEAD = (
    f'--{_BOUNDARY}\r\nContent-Disposition: form-data; name="file"; filename="a.bin"\r\n'
    "Content-Type: application/octet-stream\r\n\r\n"
).encode()
_FILE_PART_TAIL = f"\r\n--{_BOUNDARY}--\r\n".encode()
_FILE_PART_ENVELOPE_BYTES = len(_FILE_PART_HEAD) + len(_FILE_PART_TAIL)


def _file_multipart(file_size: int) -> bytes:
    return _FILE_PART_HEAD + b"x" * file_size + _FILE_PART_TAIL


def _create_app_with_import_limit(
    import_limit: int,
    router_registrar: Callable[[FastAPI], None],
    *,
    app_info: AppInfo,
    static_file_paths: StaticFilePaths,
    api_routing_config: APIRoutingConfig,
) -> FastAPI:
    from tests.settings_factory import make_test_settings

    settings = make_test_settings()
    settings.export = settings.export.model_copy(update={"zip_import_max_archive_bytes": import_limit})
    return create_app(
        settings=settings,
        dev_frontend_ports=[],
        dev_hosts=[],
        app_info=app_info,
        static_file_paths=static_file_paths,
        api_routing_config=api_routing_config,
        recovery_sweep_runner=_noop_recovery_sweep_runner,
        router_registrar=router_registrar,
    )


@pytest.mark.asyncio
async def test_create_app_accepts_max_import_file_with_multipart_envelope_and_rejects_cap_plus_one(
    app_info: AppInfo,
    static_file_paths: StaticFilePaths,
    api_routing_config: APIRoutingConfig,
) -> None:
    """A real multipart upload of a maximum-size import file passes under a non-default runtime limit."""
    import httpx2 as httpx

    def register(app: FastAPI) -> None:
        @app.post("/api/echo-file")
        async def echo_file(file: UploadFile) -> dict[str, int]:
            return {"length": len(await file.read())}

    app = _create_app_with_import_limit(
        40 * _MIB,
        register,
        app_info=app_info,
        static_file_paths=static_file_paths,
        api_routing_config=api_routing_config,
    )
    transport = httpx.ASGITransport(app=app)

    async def post(file_size: int) -> httpx.Response:
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            return await client.post("/api/echo-file", content=_file_multipart(file_size), headers=_MULTIPART_HEADERS)

    cap = 41 * _MIB  # 40 MiB import limit (largest file limit) + 1 MiB envelope allowance
    at_import_limit = await post(40 * _MIB)
    assert at_import_limit.status_code == 200
    assert at_import_limit.json() == {"length": 40 * _MIB}
    assert (await post(cap - _FILE_PART_ENVELOPE_BYTES)).status_code == 200  # whole body exactly at the cap
    assert (await post(cap - _FILE_PART_ENVELOPE_BYTES + 1)).status_code == 413  # body is cap + 1

    app.state.settings = app.state.settings.model_copy(
        update={
            "export": app.state.settings.export.model_copy(update={"zip_import_max_archive_bytes": 2 * _MIB}),
        }
    )
    assert (await post(26 * _MIB - _FILE_PART_ENVELOPE_BYTES)).status_code == 200
    assert (await post(26 * _MIB - _FILE_PART_ENVELOPE_BYTES + 1)).status_code == 413


def _media_upload_app(
    usecase: AsyncMock, *, app_info: AppInfo, static_file_paths: StaticFilePaths, api_routing_config: APIRoutingConfig
) -> tuple[FastAPI, str]:
    from filomesa.domain.entities.user import User
    from filomesa.presentation.api.auth import get_current_user
    from filomesa.presentation.api.media import router as media_router
    from filomesa.presentation.dependencies.media_dependencies import get_upload_media_usecase
    from tests.factories import make_typed_double

    app = _create_app_with_import_limit(
        2 * _MIB,
        lambda app_: app_.include_router(media_router),
        app_info=app_info,
        static_file_paths=static_file_paths,
        api_routing_config=api_routing_config,
    )
    user = make_typed_double(User, id=uuid4())
    app.dependency_overrides[get_current_user] = lambda: user
    app.dependency_overrides[get_upload_media_usecase] = lambda: usecase
    path = next(r.path for r in media_router.routes if isinstance(r, APIRoute) and "POST" in (r.methods or set()))
    return app, path


def _purpose_field() -> bytes:
    return (f'--{_BOUNDARY}\r\nContent-Disposition: form-data; name="purpose"\r\n\r\nvision\r\n').encode()


def _upload_result() -> MediaUploadResult:
    return MediaUploadResult(
        media_asset_id=uuid4(),
        expires_at=datetime.now(UTC) + timedelta(hours=1),
        content_type="image/jpeg",
        source_size_bytes=8,
        original_variant_size_bytes=8,
        processing_source=MediaProcessingSource.RAW,
    )


@pytest.mark.asyncio
async def test_media_upload_rejected_by_body_cap_never_reaches_the_usecase(
    app_info: AppInfo,
    static_file_paths: StaticFilePaths,
    api_routing_config: APIRoutingConfig,
) -> None:
    """Oversized body and mid-spool client cancellation leave storage/UoW untouched; in-cap upload is the control."""
    import httpx2 as httpx

    usecase = AsyncMock()
    usecase.execute.return_value = _upload_result()
    app, path = _media_upload_app(
        usecase, app_info=app_info, static_file_paths=static_file_paths, api_routing_config=api_routing_config
    )
    transport = httpx.ASGITransport(app=app)
    # Runtime import limit 2 MiB, so the largest file limit is the 25 MiB audio limit and the body cap is 26 MiB.
    body_head = _purpose_field() + _FILE_PART_HEAD

    async def post(file_size: int) -> httpx.Response:
        content = body_head + b"x" * file_size + _FILE_PART_TAIL
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            return await client.post(path, content=content, headers=_MULTIPART_HEADERS)

    rejected = await post(27 * _MIB)
    assert rejected.status_code == 413
    usecase.execute.assert_not_awaited()

    sent_first = asyncio.Event()
    sent: list[bool] = []

    async def stalled_receive() -> Message:
        if not sent:
            sent.append(True)
            return {"type": "http.request", "body": body_head + b"x" * 1000, "more_body": True}
        sent_first.set()
        await asyncio.Event().wait()
        raise AssertionError("unreachable")

    async def discard(message: Message) -> None:
        del message

    scope: Scope = {
        "type": "http",
        "method": "POST",
        "path": path,
        "raw_path": path.encode(),
        "headers": [(b"content-type", _MULTIPART_HEADERS["content-type"].encode())],
        "query_string": b"",
        "scheme": "http",
        "server": ("test", 80),
        "client": ("test", 1),
        "http_version": "1.1",
        "root_path": "",
        "state": {},
    }
    task = asyncio.create_task(app(scope, stalled_receive, discard))
    await sent_first.wait()
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    usecase.execute.assert_not_awaited()

    accepted = await post(8)
    assert accepted.status_code == 200
    usecase.execute.assert_awaited_once()
