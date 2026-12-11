"""Tests for AuthConfig implementation."""

import pytest

from filomesa.domain.constants import SecuritySettings
from filomesa.infrastructure.config.auth_config import AuthConfig


class TestAuthConfig:
    """Test cases for session auth configuration."""

    @pytest.fixture
    def auth_config(self) -> AuthConfig:
        return AuthConfig()

    def test_defaults_to_security_settings(self, auth_config: AuthConfig) -> None:
        assert auth_config.access_session_expire_seconds == SecuritySettings.ACCESS_SESSION_EXPIRE_SECONDS
        assert auth_config.refresh_token_expire_seconds == SecuritySettings.REFRESH_TOKEN_EXPIRE_SECONDS

    def test_custom_values(self) -> None:
        config = AuthConfig(access_session_expire_seconds=900, refresh_token_expire_seconds=86_400)

        assert config.access_session_expire_seconds == 900
        assert config.refresh_token_expire_seconds == 86_400

    def test_implements_auth_config_interface(self, auth_config: AuthConfig) -> None:
        from filomesa.domain.auth.config import AuthConfigInterface

        assert isinstance(auth_config, AuthConfigInterface)

    def test_properties_are_readonly(self, auth_config: AuthConfig) -> None:
        with pytest.raises(AttributeError):
            object.__setattr__(auth_config, "access_session_expire_seconds", 1000)
