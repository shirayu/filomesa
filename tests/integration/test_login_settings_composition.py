"""Login integration tests for the production settings composition path."""

from __future__ import annotations

import asyncio
import uuid
from unittest.mock import AsyncMock, patch

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from filomesa.domain.services.password_service import PasswordDomainService
from filomesa.infrastructure.database.connection import DatabaseManager
from filomesa.infrastructure.database.models import UserRole
from filomesa.infrastructure.database.unit_of_work import SqlAlchemyUnitOfWork
from filomesa.infrastructure.security.password_hasher import BoundedPasswordHasher
from filomesa.infrastructure.security.services import PasswordSecurityService
from filomesa.presentation.server_factory import create_app_factory
from filomesa.usecase.user.create import CreateUserUseCase, CreateUserUseCaseRequest
from tests import auth_cookie_names
from tests.auth_cookie_names import CSRF_COOKIE, REFRESH_COOKIE, SESSION_COOKIE
from tests.factories import make_http_test_client


async def _create_login_user(database_url: str) -> tuple[str, str]:
    username = f"login_settings_{uuid.uuid4().hex}"
    password = "IntegrationPassword123!"
    db_manager = DatabaseManager(database_url)

    def session_factory() -> AsyncSession:
        return AsyncSession(db_manager.engine)

    password_hasher = BoundedPasswordHasher(PasswordSecurityService())
    try:
        usecase = CreateUserUseCase(
            SqlAlchemyUnitOfWork(session_factory),
            PasswordDomainService(PasswordSecurityService(), password_hasher),
        )
        await usecase.execute(
            CreateUserUseCaseRequest(
                username=username,
                email=None,
                password=password,
                role=UserRole.ADMIN,
            )
        )
    finally:
        password_hasher.close()
        await db_manager.close()

    return username, password


def _cookie_header(response_headers: list[str], cookie_name: str) -> str:
    prefix = f"{cookie_name}="
    return next(header for header in response_headers if header.startswith(prefix))


@pytest.mark.parametrize("cookie_secure", [False, True])
def test_login_cookie_security_uses_composed_environment_setting(
    isolated_database_url: str,
    isolated_runtime_database_url: str,
    monkeypatch: pytest.MonkeyPatch,
    cookie_secure: bool,
) -> None:
    """DB-backed startup must preserve cookie security and browser-session behavior."""
    if cookie_secure:
        csrf_name, session_name = auth_cookie_names.CSRF_COOKIE, auth_cookie_names.SESSION_COOKIE
    else:
        csrf_name, session_name = auth_cookie_names.INSECURE_CSRF_COOKIE, auth_cookie_names.INSECURE_SESSION_COOKIE
    username, password = asyncio.run(_create_login_user(isolated_database_url))
    monkeypatch.setenv("FILOMESA_DATABASE_URL", isolated_runtime_database_url)
    monkeypatch.setenv("FILOMESA_AUTH__COOKIE_SECURE", str(cookie_secure).lower())
    monkeypatch.setenv("FILOMESA_AUTH__REFRESH_TOKEN_HASH_PEPPER", "test-refresh-pepper-000000000000")
    monkeypatch.setenv("FILOMESA_AUTH__AUTH_SESSION_TOKEN_HASH_PEPPER", "test-session-pepper-000000000000")
    monkeypatch.setenv("FILOMESA_RUNTIME_WRITE__EPOCH_TOKEN", "test-runtime-write-token-000000000000000000000")
    monkeypatch.setenv("FILOMESA_MAINTENANCE__ENABLED", "false")
    monkeypatch.setenv("FILOMESA_WORKFLOW_PRESETS_DIR", "examples/workflow")

    app = create_app_factory()
    assert app.state.settings.auth.cookie_secure is cookie_secure

    with (
        patch(
            "filomesa.infrastructure.storage.s3.S3StorageService.check_health",
            new=AsyncMock(return_value=True),
        ),
        make_http_test_client(app, base_url="http://testserver", same_origin=True) as client,
    ):
        csrf_response = client.get("/auth/csrf")
        assert csrf_response.status_code == 200
        assert csrf_name in client.cookies

        login_response = client.post(
            "/auth/login",
            data={"username": username, "password": password},
        )
        assert login_response.status_code == 200

        session_cookie = _cookie_header(
            login_response.headers.get_list("set-cookie"),
            session_name,
        )
        attributes = {part.strip().lower() for part in session_cookie.split(";")[1:]}
        assert ("secure" in attributes) is cookie_secure

        if not cookie_secure:
            me_response = client.get("/api/users/me")
            assert me_response.status_code == 200
            assert me_response.json()["username"] == username


def test_login_cookies_are_host_only_when_cookie_domain_unset(
    isolated_database_url: str,
    isolated_runtime_database_url: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Cookie Domain attribute must be absent when cookie_domain is not configured."""
    username, password = asyncio.run(_create_login_user(isolated_database_url))
    monkeypatch.setenv("FILOMESA_DATABASE_URL", isolated_runtime_database_url)
    monkeypatch.setenv("FILOMESA_AUTH__REFRESH_TOKEN_HASH_PEPPER", "test-refresh-pepper-000000000000")
    monkeypatch.setenv("FILOMESA_AUTH__AUTH_SESSION_TOKEN_HASH_PEPPER", "test-session-pepper-000000000000")
    monkeypatch.setenv("FILOMESA_RUNTIME_WRITE__EPOCH_TOKEN", "test-runtime-write-token-000000000000000000000")
    monkeypatch.setenv("FILOMESA_MAINTENANCE__ENABLED", "false")
    monkeypatch.setenv("FILOMESA_WORKFLOW_PRESETS_DIR", "examples/workflow")

    app = create_app_factory()
    assert app.state.settings.auth.cookie_domain is None

    with (
        patch(
            "filomesa.infrastructure.storage.s3.S3StorageService.check_health",
            new=AsyncMock(return_value=True),
        ),
        make_http_test_client(app, base_url="http://testserver", same_origin=True) as client,
    ):
        csrf_response = client.get("/auth/csrf")
        csrf_cookie = _cookie_header(csrf_response.headers.get_list("set-cookie"), CSRF_COOKIE)
        assert "domain=" not in csrf_cookie.lower()

        login_response = client.post(
            "/auth/login",
            data={"username": username, "password": password},
        )
        assert login_response.status_code == 200

        session_cookie = _cookie_header(
            login_response.headers.get_list("set-cookie"),
            SESSION_COOKIE,
        )
        refresh_cookie = _cookie_header(
            login_response.headers.get_list("set-cookie"),
            REFRESH_COOKIE,
        )
        assert "domain=" not in session_cookie.lower()
        assert "domain=" not in refresh_cookie.lower()


def test_login_cookies_carry_configured_domain_attribute(
    isolated_database_url: str,
    isolated_runtime_database_url: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Cookie Domain attribute must be present on session/refresh/CSRF cookies when configured."""
    username, password = asyncio.run(_create_login_user(isolated_database_url))
    monkeypatch.setenv("FILOMESA_DATABASE_URL", isolated_runtime_database_url)
    monkeypatch.setenv("FILOMESA_AUTH__COOKIE_DOMAIN", ".filomesa.example")
    monkeypatch.setenv("FILOMESA_AUTH__REFRESH_TOKEN_HASH_PEPPER", "test-refresh-pepper-000000000000")
    monkeypatch.setenv("FILOMESA_AUTH__AUTH_SESSION_TOKEN_HASH_PEPPER", "test-session-pepper-000000000000")
    monkeypatch.setenv("FILOMESA_RUNTIME_WRITE__EPOCH_TOKEN", "test-runtime-write-token-000000000000000000000")
    monkeypatch.setenv("FILOMESA_MAINTENANCE__ENABLED", "false")
    monkeypatch.setenv("FILOMESA_WORKFLOW_PRESETS_DIR", "examples/workflow")

    app = create_app_factory()
    assert app.state.settings.auth.cookie_domain == ".filomesa.example"

    with (
        patch(
            "filomesa.infrastructure.storage.s3.S3StorageService.check_health",
            new=AsyncMock(return_value=True),
        ),
        make_http_test_client(app, base_url="http://testserver", same_origin=True) as client,
    ):
        csrf_response = client.get("/auth/csrf")
        csrf_cookie = _cookie_header(csrf_response.headers.get_list("set-cookie"), CSRF_COOKIE)
        assert "domain=.filomesa.example" in csrf_cookie.lower()

        login_response = client.post(
            "/auth/login",
            data={"username": username, "password": password},
        )
        assert login_response.status_code == 200

        session_cookie = _cookie_header(
            login_response.headers.get_list("set-cookie"),
            SESSION_COOKIE,
        )
        refresh_cookie = _cookie_header(
            login_response.headers.get_list("set-cookie"),
            REFRESH_COOKIE,
        )
        assert "domain=.filomesa.example" in session_cookie.lower()
        assert "domain=.filomesa.example" in refresh_cookie.lower()
