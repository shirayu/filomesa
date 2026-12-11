"""Test SQL injection prevention in repository layer."""

import inspect
from collections.abc import Awaitable, Callable
from unittest.mock import AsyncMock, Mock

import pytest
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql import Select

from filomesa.domain.value_objects.api_key import HashedApiKey
from filomesa.infrastructure.database.repositories.api_key import ApiKeyRepository
from filomesa.infrastructure.database.repositories.user import UserRepository

# Payloads that would corrupt the query if ever concatenated into raw SQL text
# instead of bound as a parameter value.
SQL_INJECTION_PAYLOADS = [
    "nonexistent' OR '1'='1",
    "'; DROP TABLE users; --",
    "' UNION SELECT hashed_password FROM users --",
    "admin'--",
]


def _make_mock_session() -> AsyncMock:
    mock_session = AsyncMock(spec=AsyncSession)
    mock_result: Mock = Mock()
    mock_result.scalars.return_value.first.return_value = None
    mock_result.first.return_value = None
    mock_result.scalar_one_or_none.return_value = None
    mock_session.execute.return_value = mock_result
    return mock_session


def _assert_payload_is_bound_not_interpolated(executed_stmt: Select[tuple[object, ...]], payload: str) -> None:
    """Independent oracle: compile the actual statement the repository executed and
    verify the payload only ever appears as a bound parameter value, never spliced
    into the SQL text itself. A regression that builds the WHERE clause via string
    formatting/concatenation would put the raw payload (including its quote/comment
    syntax) directly into the compiled SQL text and would fail this assertion."""
    compiled = executed_stmt.compile(compile_kwargs={"literal_binds": False})
    sql_text = str(compiled)

    assert payload not in sql_text, f"Payload leaked into SQL text (not parameterized): {sql_text}"
    assert payload in compiled.params.values(), f"Payload was not bound as a query parameter: {compiled.params}"


class TestSQLInjectionPrevention:
    """Test SQL injection prevention mechanisms."""

    class TestParameterizedQueryUsage:
        """Verify malicious input reaches the database only as a bound parameter."""

        @pytest.mark.asyncio
        @pytest.mark.parametrize("payload", SQL_INJECTION_PAYLOADS)
        async def test_get_user_by_username_parameterizes_payload(self, payload: str) -> None:
            mock_session = _make_mock_session()
            repo = UserRepository(mock_session)

            result = await repo.get_user_by_username(payload)

            assert result is None
            executed_stmt = mock_session.execute.call_args.args[0]
            _assert_payload_is_bound_not_interpolated(executed_stmt, payload)

        @pytest.mark.asyncio
        @pytest.mark.parametrize("payload", SQL_INJECTION_PAYLOADS)
        async def test_get_user_by_email_parameterizes_payload(self, payload: str) -> None:
            mock_session = _make_mock_session()
            repo = UserRepository(mock_session)

            result = await repo.get_user_by_email(payload)

            assert result is None
            executed_stmt = mock_session.execute.call_args.args[0]
            _assert_payload_is_bound_not_interpolated(executed_stmt, payload)

        @pytest.mark.asyncio
        @pytest.mark.parametrize("payload", SQL_INJECTION_PAYLOADS)
        async def test_get_user_with_password_hash_parameterizes_payload(self, payload: str) -> None:
            mock_session = _make_mock_session()
            from filomesa.infrastructure.database.repositories.local_credential import LocalCredentialRepository

            repo = LocalCredentialRepository(mock_session)

            result = await repo.get_user_with_password_hash(payload)

            assert result is None
            executed_stmt = mock_session.execute.call_args.args[0]
            _assert_payload_is_bound_not_interpolated(executed_stmt, payload)

        @pytest.mark.asyncio
        @pytest.mark.parametrize("payload", SQL_INJECTION_PAYLOADS)
        async def test_get_api_key_by_hash_parameterizes_payload(self, payload: str) -> None:
            mock_session = _make_mock_session()
            repo = ApiKeyRepository(mock_session)

            result = await repo.get_api_key_by_hash(HashedApiKey(payload))

            assert result is None
            executed_stmt = mock_session.execute.call_args.args[0]
            _assert_payload_is_bound_not_interpolated(executed_stmt, payload)

        def test_no_string_concatenation_in_queries(self) -> None:
            """Verify that repositories don't use dangerous string concatenation.

            This is a structural cross-check kept alongside the runtime parameterization
            tests above: it catches source patterns that would build query text via
            interpolation before those queries are ever compiled/executed.
            """
            user_repo_methods: list[Callable[..., Awaitable[object]]] = [
                UserRepository.get_user_by_username,
                UserRepository.get_user_by_email,
                UserRepository.get_user_by_id,
            ]

            api_key_repo_methods: list[Callable[..., Awaitable[object]]] = [
                ApiKeyRepository.get_api_key_by_hash,
                ApiKeyRepository.list_api_keys_by_user_with_usernames,
                ApiKeyRepository.list_all_api_keys_with_usernames,
            ]

            dangerous_patterns = [
                'f"',  # f-string interpolation
                '".format(',  # string format
                '" + ',  # string concatenation
                "% ",  # string formatting
            ]

            for method in user_repo_methods + api_key_repo_methods:
                source = inspect.getsource(method)
                for pattern in dangerous_patterns:
                    assert pattern not in source, f"Dangerous pattern '{pattern}' found in {method.__name__}"

    class TestEndpointConstants:
        """Test that endpoints use constants instead of string literals."""

        def test_api_endpoints_use_constants(self) -> None:
            """Verify that API routers use constants from APIRoute."""
            from filomesa.presentation.constants import APIRoute

            # Check that constants are defined
            assert hasattr(APIRoute, "CHAT_MODELS")
            assert hasattr(APIRoute, "CHAT_COMPLETIONS")

            # Verify the router files import and use these constants
            import filomesa.presentation.api.chat_completions as chat_completions_module
            import filomesa.presentation.api.chat_messages as chat_messages_module
            import filomesa.presentation.api.chat_models as chat_models_module
            import filomesa.presentation.api.chat_sessions_detail as chat_sessions_detail_module
            import filomesa.presentation.api.chat_sessions_list as chat_sessions_list_module

            chat_models_source = inspect.getsource(chat_models_module)
            chat_completions_source = inspect.getsource(chat_completions_module)
            chat_sessions_list_source = inspect.getsource(chat_sessions_list_module)
            chat_sessions_detail_source = inspect.getsource(chat_sessions_detail_module)
            chat_messages_source = inspect.getsource(chat_messages_module)

            # Should use APIRoute constants, not string literals
            assert "APIRoute.CHAT_MODELS" in chat_models_source
            assert "APIRoute.CHAT_COMPLETIONS" in chat_completions_source

            # Should not have hardcoded endpoint strings in router decorators
            dangerous_endpoint_patterns = [
                '@router.get("/api/models")',
                '@router.post("/api/chat/completions")',
                '@router.get("/auth/login")',
                '@router.post("/auth/login")',
            ]

            for pattern in dangerous_endpoint_patterns:
                assert pattern not in chat_models_source, f"Found hardcoded endpoint: {pattern}"
                assert pattern not in chat_completions_source, f"Found hardcoded endpoint: {pattern}"
                assert pattern not in chat_sessions_list_source, f"Found hardcoded endpoint: {pattern}"
                assert pattern not in chat_sessions_detail_source, f"Found hardcoded endpoint: {pattern}"
                assert pattern not in chat_messages_source, f"Found hardcoded endpoint: {pattern}"
