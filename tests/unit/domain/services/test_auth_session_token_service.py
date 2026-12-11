"""Tests for auth session token domain service."""

import pytest

from filomesa.domain.services.auth_session_token_service import AuthSessionTokenDomainService
from filomesa.infrastructure.security.services import AuthSessionTokenSecurityService


def test_auth_session_token_pair_uses_hmac_sha256_hash() -> None:
    """Generated auth session tokens should be stored as HMAC-SHA256 hashes."""
    service = AuthSessionTokenDomainService(AuthSessionTokenSecurityService("test-pepper"))

    plain_token, token_hash = service.create_token_pair()

    assert plain_token
    assert len(token_hash) == 64
    assert service.authenticate_token(plain_token, token_hash) is True


def test_auth_session_token_security_service_rejects_empty_pepper() -> None:
    """AuthSessionTokenSecurityService must reject an empty pepper string."""
    with pytest.raises(ValueError, match="pepper"):
        AuthSessionTokenSecurityService("")


def test_auth_session_token_hash_depends_on_pepper() -> None:
    """Changing the pepper should change the auth session token hash."""
    first_service = AuthSessionTokenDomainService(AuthSessionTokenSecurityService("first-pepper"))
    second_service = AuthSessionTokenDomainService(AuthSessionTokenSecurityService("second-pepper"))
    plain_token, first_hash = first_service.create_token_pair()

    assert second_service.hash_token(plain_token) != first_hash
    assert second_service.authenticate_token(plain_token, first_hash) is False
