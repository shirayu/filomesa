"""Correctness and resource-invariant tests for Dependency Injection."""

import asyncio
from collections.abc import Coroutine
from typing import Any
from unittest.mock import Mock

import pytest
from fastapi import FastAPI
from starlette.requests import Request

from filomesa.domain.repositories.api_key_repository import ApiKeyRepositoryInterface
from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface
from filomesa.domain.repositories.user_by_id_query import UserByIdQueryRepositoryInterface
from filomesa.domain.repositories.user_repository import UserRepositoryInterface
from filomesa.domain.services.auth_session_token_service import AuthSessionTokenDomainService
from filomesa.domain.services.encryption_service import EncryptionServiceInterface
from filomesa.domain.services.password_service import PasswordHasherInterface, PasswordServiceInterface
from filomesa.presentation.dependencies.api_key_usecase_dependencies import get_api_key_domain_service
from filomesa.presentation.dependencies.auth_usecase_dependencies import get_get_current_user_usecase
from filomesa.presentation.dependencies.user_usecase_dependencies import (
    get_password_domain_service,
    get_user_domain_service,
)


def _create_request() -> Request:
    """Create a minimal FastAPI request with fresh application state."""
    app = FastAPI()
    # ASGI scope dict - using cast since Starlette's Scope type is complex
    scope: dict[str, Any] = {
        "type": "http",
        "http_version": "1.1",
        "method": "GET",
        "path": "/",
        "raw_path": b"/",
        "query_string": b"",
        "headers": [],
        "client": ("127.0.0.1", 8000),
        "server": ("127.0.0.1", 8000),
        "app": app,
    }
    return Request(scope)


@pytest.fixture
def mock_repositories_and_services() -> dict[str, Mock]:
    """Create mock repositories and services."""
    return {
        "user_repository": Mock(spec=UserRepositoryInterface),
        "user_by_id_query": Mock(spec=UserByIdQueryRepositoryInterface),
        "api_key_repo": Mock(spec=ApiKeyRepositoryInterface),
        "auth_session_token_service": Mock(spec=AuthSessionTokenDomainService),
        "encryption_service": Mock(spec=EncryptionServiceInterface),
        "password_service": Mock(spec=PasswordServiceInterface),
        "password_hasher": Mock(spec=PasswordHasherInterface),
        "uow": Mock(spec=UnitOfWorkInterface),
    }


@pytest.fixture
def di_request() -> Request:
    """Provide a request object with isolated application state per test."""
    return _create_request()


class TestDIInvariants:
    """Test dependency injection creation invariants."""

    @pytest.mark.asyncio
    async def test_domain_service_singleton_optimization(
        self,
        mock_repositories_and_services: dict[str, Mock],
        di_request: Request,
    ) -> None:
        """Create a distinct API-key domain service for every request dependency call."""
        services: list[Any] = []
        for _ in range(100):
            service = await get_api_key_domain_service(
                request=di_request,
                api_key_repository=mock_repositories_and_services["api_key_repo"],
                user_repository=mock_repositories_and_services["user_repository"],
                encryption_service=mock_repositories_and_services["encryption_service"],
            )
            services.append(service)
        assert len(services) == 100
        assert all(service is not None for service in services)
        assert len({id(service) for service in services}) == 100

    @pytest.mark.asyncio
    async def test_user_domain_service_singleton_optimization(
        self,
        mock_repositories_and_services: dict[str, Mock],
        di_request: Request,
    ) -> None:
        """Create valid user domain services from the request dependencies."""
        services: list[Any] = []
        for _ in range(100):
            password_domain_service = await get_password_domain_service(
                request=di_request,
                password_service=mock_repositories_and_services["password_service"],
                password_hasher=mock_repositories_and_services["password_hasher"],
            )
            service = await get_user_domain_service(
                request=di_request,
                user_repository=mock_repositories_and_services["user_repository"],
                password_domain_service=password_domain_service,
            )
            services.append(service)
        assert len(services) == 100
        assert all(service is not None for service in services)

    @pytest.mark.asyncio
    async def test_usecase_creation_invariants(
        self,
        mock_repositories_and_services: dict[str, Mock],
        di_request: Request,
    ) -> None:
        """Create valid use cases from the API-key service dependencies."""
        usecases: list[Any] = []
        for _ in range(50):
            api_key_service = await get_api_key_domain_service(
                request=di_request,
                api_key_repository=mock_repositories_and_services["api_key_repo"],
                user_repository=mock_repositories_and_services["user_repository"],
                encryption_service=mock_repositories_and_services["encryption_service"],
            )
            usecase = await get_get_current_user_usecase(
                user_by_id_query=mock_repositories_and_services["user_by_id_query"],
                api_key_domain_service=api_key_service,
                auth_session_token_domain_service=mock_repositories_and_services["auth_session_token_service"],
                uow=mock_repositories_and_services["uow"],
            )
            usecases.append(usecase)
        assert len(usecases) == 50
        assert all(uc is not None for uc in usecases)

    @pytest.mark.asyncio
    async def test_concurrent_di_invariants(
        self,
        mock_repositories_and_services: dict[str, Mock],
        di_request: Request,
    ) -> None:
        """Create distinct API-key services under concurrent dependency calls."""

        async def create_services() -> list[Any]:
            tasks: list[Coroutine[Any, Any, Any]] = []
            for _ in range(20):
                task = get_api_key_domain_service(
                    request=di_request,
                    api_key_repository=mock_repositories_and_services["api_key_repo"],
                    user_repository=mock_repositories_and_services["user_repository"],
                    encryption_service=mock_repositories_and_services["encryption_service"],
                )
                tasks.append(task)
            services: list[Any] = await asyncio.gather(*tasks)
            return services

        services = await create_services()
        assert len(services) == 20
        assert all(service is not None for service in services)
        assert len({id(service) for service in services}) == 20

    def test_memory_efficiency(self, mock_repositories_and_services: dict[str, Mock]) -> None:
        """Keep repeated dependency construction within the object-footprint invariant."""
        import gc

        gc.collect()
        initial_objects = len(gc.get_objects())

        services: list[Any] = []
        for _ in range(100):
            from filomesa.domain.services.api_key_domain_service import ApiKeyDomainService
            from filomesa.domain.services.encryption_service import EncryptionDomainService

            encryption_domain_service = EncryptionDomainService(mock_repositories_and_services["encryption_service"])
            service = ApiKeyDomainService(
                mock_repositories_and_services["api_key_repo"],
                mock_repositories_and_services["user_repository"],
                encryption_domain_service,
            )
            services.append(service)

        gc.collect()
        final_objects = len(gc.get_objects())
        object_increase = final_objects - initial_objects

        assert object_increase < 300, f"Too many objects created: {object_increase}"
