"""Stub implementations for domain service classes."""

from collections.abc import AsyncGenerator, Callable, Sequence
from typing import Any

from filomesa.domain.repositories.api_key_repository import ApiKeyRepositoryInterface
from filomesa.domain.repositories.local_credential_repository import LocalCredentialRepositoryInterface
from filomesa.domain.repositories.user_repository import UserRepositoryInterface
from filomesa.domain.services.api_key_domain_service import ApiKeyDomainService
from filomesa.domain.services.auth_session_token_service import (
    AuthSessionTokenDomainService,
    AuthSessionTokenServiceInterface,
)
from filomesa.domain.services.chat_service import (
    ChatDomainService,
    ChatServiceInterface,
)
from filomesa.domain.services.encryption_service import EncryptionDomainService
from filomesa.domain.services.password_service import (
    PasswordDomainService,
    PasswordHasherInterface,
    PasswordServiceInterface,
)
from filomesa.domain.services.user_domain_service import UserDomainService
from filomesa.domain.value_objects.auth_session_token import AuthSessionTokenHash, PlainAuthSessionToken
from filomesa.domain.value_objects.chat_completion_result import ChatCompletionResult as ChatCompletion
from filomesa.domain.value_objects.chat_request import ChatCompletionRequest, ChatStreamRequest
from filomesa.domain.value_objects.chat_stream_event import ChatStreamEvent
from filomesa.domain.value_objects.provider_model import ProviderModel as Model
from tests.unit.stubs.chat_stream_events import event_from_sse_fixture

from .helpers import CallTracker
from .other_services import StubEncryptionService


class StubPasswordService(PasswordServiceInterface):
    """Stub implementation of PasswordServiceInterface for testing."""

    @staticmethod
    def hash_password(password: str) -> str:
        """Hash a password (stub implementation)."""
        return f"hashed_{password}"

    @staticmethod
    def verify_password(plain_password: str, hashed_password: str) -> bool:
        """Verify a password against its hash (stub implementation)."""
        return hashed_password == f"hashed_{plain_password}"

    @staticmethod
    def is_strong_password(password: str) -> bool:
        """Check if password meets strength requirements (stub implementation)."""
        return len(password) >= 8


class StubPasswordHasher(PasswordHasherInterface):
    """Stub async implementation of PasswordHasherInterface for testing."""

    async def hash_password(self, password: str) -> str:
        """Hash a password (stub implementation)."""
        return f"hashed_{password}"

    async def verify_password(self, plain_password: str, hashed_password: str) -> bool:
        """Verify a password against its hash (stub implementation)."""
        return hashed_password == f"hashed_{plain_password}"


class StubAuthSessionTokenService(AuthSessionTokenServiceInterface):
    """Stub implementation of auth session token hashing."""

    def __init__(self) -> None:
        self.generate_secure_token_calls = CallTracker()
        self.hash_token_calls = CallTracker()
        self.verify_token_calls = CallTracker()

    def generate_secure_token(self, nbytes: int = 32) -> PlainAuthSessionToken:
        self.generate_secure_token_calls.record(nbytes)
        return PlainAuthSessionToken.validate("s" * 43)

    def hash_token(self, token: PlainAuthSessionToken) -> AuthSessionTokenHash:
        self.hash_token_calls.record(token)
        return AuthSessionTokenHash.validate("f" * 64)

    def verify_token(self, token: PlainAuthSessionToken, token_hash: AuthSessionTokenHash) -> bool:
        self.verify_token_calls.record(token, token_hash)
        return self.hash_token(token) == token_hash


class StubChatService(ChatServiceInterface):
    """Stub implementation of ChatServiceInterface for testing."""

    def __init__(self) -> None:
        """Initialize with empty model list and default responses."""
        self._models: list[Model] = []
        self._completion_response: ChatCompletion | None = None
        self._stream_chunks: list[str] = []
        self._stream_factory: Callable[[], AsyncGenerator[Any, Any]] | None = None

        # Optional side effects for simulating failures
        self.get_available_models_side_effect: Exception | None = None
        self.complete_chat_side_effect: Exception | None = None
        self.stream_chat_side_effect: Exception | None = None

        # Call tracking
        self.get_available_models_calls = CallTracker()
        self.complete_chat_calls = CallTracker()
        self.stream_chat_calls = CallTracker()

    def set_models(self, models: Sequence[Model]) -> None:
        """Set available models returned by the stub."""
        self._models = list(models)

    def set_completion_response(self, completion: ChatCompletion) -> None:
        """Set the completion response for complete_chat."""
        self._completion_response = completion

    def set_stream_chunks(self, chunks: Sequence[str]) -> None:
        """Set chunks used for streaming responses."""
        self._stream_chunks = list(chunks)
        self._stream_factory = None

    def set_stream_factory(self, factory: Callable[[], AsyncGenerator[Any, Any]]) -> None:
        """Provide a custom factory for streaming responses."""
        self._stream_factory = factory

    async def get_available_models(self) -> list[Model]:
        """Get available models from the provider (stub implementation)."""
        self.get_available_models_calls.record()
        if self.get_available_models_side_effect:
            raise self.get_available_models_side_effect
        return list(self._models)

    async def complete_chat(self, request: ChatCompletionRequest) -> ChatCompletion:
        """Handle non-streaming chat completion (stub implementation)."""
        self.complete_chat_calls.record(request)
        if self.complete_chat_side_effect:
            raise self.complete_chat_side_effect
        if self._completion_response is None:
            raise AssertionError("Completion response not configured for StubChatService")
        return self._completion_response

    def stream_chat(self, request: ChatStreamRequest) -> AsyncGenerator[ChatStreamEvent, Any]:
        """Handle streaming chat completion (stub implementation)."""
        self.stream_chat_calls.record(request)
        if self.stream_chat_side_effect:
            raise self.stream_chat_side_effect
        if self._stream_factory:
            return self._convert_stream_factory(self._stream_factory())
        return self._build_stream_generator()

    async def _convert_stream_factory(self, stream: AsyncGenerator[Any, Any]) -> AsyncGenerator[ChatStreamEvent, Any]:
        async for event in stream:
            yield event if not isinstance(event, str) else event_from_sse_fixture(event)

    async def _default_stream_generator(self) -> AsyncGenerator[ChatStreamEvent, Any]:
        """Default streaming generator when no factory provided."""
        for chunk in self._stream_chunks:
            yield event_from_sse_fixture(chunk)

    def _build_stream_generator(self) -> AsyncGenerator[ChatStreamEvent, Any]:
        """Build a streaming generator based on configured chunks."""
        return self._default_stream_generator()


def create_stub_password_domain_service() -> PasswordDomainService:
    """Create a stub PasswordDomainService with stub password service and hasher."""
    password_service = StubPasswordService()
    password_hasher = StubPasswordHasher()
    return PasswordDomainService(password_service=password_service, password_hasher=password_hasher)


def create_stub_auth_session_token_domain_service() -> AuthSessionTokenDomainService:
    """Create a stub AuthSessionTokenDomainService."""
    return AuthSessionTokenDomainService(StubAuthSessionTokenService())


def create_stub_chat_domain_service() -> ChatDomainService:
    """Create a stub ChatDomainService with stub chat service."""
    chat_service = StubChatService()
    return ChatDomainService(chat_service=chat_service)


def create_stub_encryption_domain_service() -> EncryptionDomainService:
    """Create a stub EncryptionDomainService with stub encryption service."""
    encryption_service = StubEncryptionService()
    return EncryptionDomainService(encryption_service=encryption_service)


def create_stub_api_key_domain_service(
    api_key_repository: ApiKeyRepositoryInterface,
    user_repository: UserRepositoryInterface,
    encryption_service: EncryptionDomainService | None = None,
) -> ApiKeyDomainService:
    """Create a stub ApiKeyDomainService with provided repositories."""
    if encryption_service is None:
        encryption_service = create_stub_encryption_domain_service()
    return ApiKeyDomainService(
        api_key_repository=api_key_repository,
        user_repository=user_repository,
        encryption_service=encryption_service,
    )


def create_stub_user_domain_service(
    user_repository: UserRepositoryInterface,
    password_service: PasswordDomainService,
    local_credentials: LocalCredentialRepositoryInterface,
) -> UserDomainService:
    """Create a stub UserDomainService with provided repositories."""
    return UserDomainService(
        user_repository=user_repository,
        password_service=password_service,
        local_credential_repository=local_credentials,
    )
