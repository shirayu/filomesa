"""Authentication use cases."""
# lint: compat-export-ok - usecase package API; presentation layer imports multiple use cases per feature at once

from .authenticate_user import AuthenticateUserUseCase, AuthenticateUserUseCaseRequest, AuthenticateUserUseCaseResponse
from .get_current_user import (
    AuthCredentialSource,
    AuthMethod,
    GetCurrentUserUseCase,
    GetCurrentUserUseCaseRequest,
    GetCurrentUserUseCaseResponse,
)
from .issue_browser_session import (
    IssueBrowserSessionUseCase,
    IssueBrowserSessionUseCaseRequest,
    IssueBrowserSessionUseCaseResponse,
)
from .logout import LogoutUseCase, LogoutUseCaseRequest, LogoutUseCaseResponse
from .refresh_token import RefreshTokenUseCase, RefreshTokenUseCaseRequest, RefreshTokenUseCaseResponse
from .reset_password import ResetPasswordUseCase, ResetPasswordUseCaseRequest, ResetPasswordUseCaseResponse
from .session_management import (
    AuthSessionResponse,
    ListAuthSessionsUseCase,
    ListAuthSessionsUseCaseRequest,
    ListAuthSessionsUseCaseResponse,
    LogoutAllUseCase,
    LogoutAllUseCaseRequest,
    LogoutAllUseCaseResponse,
    RevokeAuthSessionUseCase,
    RevokeAuthSessionUseCaseRequest,
    RevokeAuthSessionUseCaseResponse,
)

__all__ = [
    "AuthenticateUserUseCase",
    "AuthenticateUserUseCaseRequest",
    "AuthenticateUserUseCaseResponse",
    "GetCurrentUserUseCase",
    "GetCurrentUserUseCaseRequest",
    "GetCurrentUserUseCaseResponse",
    "AuthCredentialSource",
    "AuthMethod",
    "IssueBrowserSessionUseCase",
    "IssueBrowserSessionUseCaseRequest",
    "IssueBrowserSessionUseCaseResponse",
    "LogoutUseCase",
    "LogoutUseCaseRequest",
    "LogoutUseCaseResponse",
    "RefreshTokenUseCase",
    "RefreshTokenUseCaseRequest",
    "RefreshTokenUseCaseResponse",
    "ResetPasswordUseCase",
    "ResetPasswordUseCaseRequest",
    "ResetPasswordUseCaseResponse",
    "AuthSessionResponse",
    "ListAuthSessionsUseCase",
    "ListAuthSessionsUseCaseRequest",
    "ListAuthSessionsUseCaseResponse",
    "LogoutAllUseCase",
    "LogoutAllUseCaseRequest",
    "LogoutAllUseCaseResponse",
    "RevokeAuthSessionUseCase",
    "RevokeAuthSessionUseCaseRequest",
    "RevokeAuthSessionUseCaseResponse",
]
