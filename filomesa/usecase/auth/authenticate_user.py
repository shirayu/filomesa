"""Authenticate local passwords then delegate session issuance to the common issuer."""

from datetime import datetime

from filomesa.domain.constants import UserSettings
from filomesa.domain.entities.user import User
from filomesa.domain.errors.codes import AuthErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.repositories.local_credential_repository import LocalCredentialAuthenticationQueryInterface
from filomesa.domain.services.login_admission import (
    LoginAdmissionInterface,
    LoginAttemptCompletion,
    LoginAttemptOutcome,
)
from filomesa.domain.services.password_service import PasswordDomainService
from filomesa.usecase.auth.issue_browser_session import (
    IssueBrowserSessionUseCase,
    IssueBrowserSessionUseCaseRequest,
)
from filomesa.usecase.common.base import BaseUseCase
from filomesa.usecase.common.types import UseCaseRequest, UseCaseResponse


class AuthenticateUserUseCaseRequest(UseCaseRequest):
    username: str
    password: str
    user_agent: str | None = None


class AuthenticateUserUseCaseResponse(UseCaseResponse):
    user: User
    plain_session_token: str
    session_expires_at: datetime
    plain_refresh_token: str


class AuthenticateUserUseCase(BaseUseCase[AuthenticateUserUseCaseRequest, AuthenticateUserUseCaseResponse]):
    """Authenticate with username/password and issue a common browser session."""

    def __init__(
        self,
        local_credentials: LocalCredentialAuthenticationQueryInterface,
        password_service: PasswordDomainService,
        session_issuer: IssueBrowserSessionUseCase,
        login_admission: LoginAdmissionInterface,
        dummy_password_hash: str,
    ) -> None:
        self._local_credentials = local_credentials
        self._password_service = password_service
        self._session_issuer = session_issuer
        self._login_admission = login_admission
        self._dummy_password_hash = dummy_password_hash

    async def execute(self, request: AuthenticateUserUseCaseRequest) -> AuthenticateUserUseCaseResponse:
        if (
            len(request.username) > UserSettings.MAX_USERNAME_LENGTH
            or len(request.password) > UserSettings.MAX_PASSWORD_LENGTH
        ):
            raise AppException(AuthErrorCode.INVALID_CREDENTIALS)

        decision = self._login_admission.reserve(request.username)
        if decision.reservation is None:
            raise AppException(
                AuthErrorCode.LOGIN_THROTTLED,
                headers={"Retry-After": str(decision.retry_after_seconds or 1)},
            )

        outcome = LoginAttemptOutcome.ABANDONED
        try:
            user_with_hash = await self._local_credentials.get_user_with_password_hash(request.username)
            if user_with_hash is None:
                await self._password_service.authenticate_password(request.password, self._dummy_password_hash)
                outcome = LoginAttemptOutcome.CREDENTIAL_FAILURE
                raise AppException(AuthErrorCode.INVALID_CREDENTIALS)
            user, password_hash = user_with_hash
            if not await self._password_service.authenticate_password(request.password, password_hash):
                outcome = LoginAttemptOutcome.CREDENTIAL_FAILURE
                raise AppException(AuthErrorCode.INVALID_CREDENTIALS)
            if user.id is None:
                raise AppException(AuthErrorCode.USER_ID_MISSING)

            issued = await self._session_issuer.execute(
                IssueBrowserSessionUseCaseRequest(user_id=user.id, user_agent=request.user_agent)
            )
            outcome = LoginAttemptOutcome.SUCCESS
            return AuthenticateUserUseCaseResponse(
                user=issued.user,
                plain_session_token=issued.plain_session_token,
                session_expires_at=issued.session_expires_at,
                plain_refresh_token=issued.plain_refresh_token,
            )
        finally:
            self._login_admission.complete(LoginAttemptCompletion(reservation=decision.reservation, outcome=outcome))
