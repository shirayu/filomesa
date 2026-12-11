"""Tests for refresh token domain service."""

import pytest

from filomesa.domain.services.refresh_token_service import RefreshTokenDomainService
from filomesa.infrastructure.security.services import RefreshTokenSecurityService


def test_refresh_token_pair_uses_hmac_sha256_hash() -> None:
    """Generated refresh tokens should be stored as HMAC-SHA256 hashes."""
    service = RefreshTokenDomainService(RefreshTokenSecurityService("test-pepper"))

    plain_token, token_hash = service.create_token_pair()

    assert plain_token
    assert len(token_hash) == 64
    assert service.authenticate_token(plain_token, token_hash) is True


def test_refresh_token_security_service_rejects_empty_pepper() -> None:
    """RefreshTokenSecurityService must reject an empty pepper string."""
    with pytest.raises(ValueError, match="pepper"):
        RefreshTokenSecurityService("")


def test_refresh_token_hash_depends_on_pepper() -> None:
    """Changing the pepper should change the refresh token hash."""
    first_service = RefreshTokenDomainService(RefreshTokenSecurityService("first-pepper"))
    second_service = RefreshTokenDomainService(RefreshTokenSecurityService("second-pepper"))
    plain_token, first_hash = first_service.create_token_pair()

    assert second_service.hash_token(plain_token) != first_hash
    assert second_service.authenticate_token(plain_token, first_hash) is False
