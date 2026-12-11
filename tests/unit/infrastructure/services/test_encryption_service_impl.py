"""Tests for EncryptionServiceImpl."""

from unittest.mock import patch

from filomesa.domain.value_objects.api_key import PlainApiKey
from filomesa.infrastructure.services.encryption_service_impl import EncryptionServiceImpl


def test_generate_secure_key_prefix_and_length() -> None:
    service = EncryptionServiceImpl()

    with patch("filomesa.infrastructure.services.encryption_service_impl.secrets.token_urlsafe") as mocked:
        mocked.return_value = "securetoken"
        result = service.generate_secure_key(16)

    mocked.assert_called_once_with(16)
    assert result == "ak_securetoken"


def test_hash_and_verify_api_key() -> None:
    service = EncryptionServiceImpl()
    plain = PlainApiKey.validate("A" * 16)

    hashed = service.hash_api_key(plain)

    assert len(str(hashed)) == 64
    assert service.verify_api_key(plain, hashed) is True


def test_verify_api_key_mismatch() -> None:
    service = EncryptionServiceImpl()
    plain = PlainApiKey.validate("A" * 16)
    other = PlainApiKey.validate("B" * 16)

    hashed = service.hash_api_key(plain)

    assert service.verify_api_key(other, hashed) is False
