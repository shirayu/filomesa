from filomesa.domain.auth.config import AuthConfigInterface
from filomesa.domain.constants import SecuritySettings
from filomesa.domain.value_objects.identifiers import DurationSeconds


class AuthConfig(AuthConfigInterface):
    """Authentication configuration implementation."""

    def __init__(
        self,
        *,
        access_session_expire_seconds: DurationSeconds = SecuritySettings.ACCESS_SESSION_EXPIRE_SECONDS,
        refresh_token_expire_seconds: DurationSeconds = SecuritySettings.REFRESH_TOKEN_EXPIRE_SECONDS,
    ):
        self._access_session_expire_seconds = access_session_expire_seconds
        self._refresh_token_expire_seconds = refresh_token_expire_seconds

    @property
    def access_session_expire_seconds(self) -> int:
        """Access session expiration time in seconds."""
        return self._access_session_expire_seconds

    @property
    def refresh_token_expire_seconds(self) -> int:
        """Refresh token expiration time in seconds."""
        return self._refresh_token_expire_seconds
