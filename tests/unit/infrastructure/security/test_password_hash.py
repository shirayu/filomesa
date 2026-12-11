"""Tests for the Argon2id-only password hashing contract."""

from unittest.mock import patch

from argon2 import PasswordHasher

from filomesa.domain.constants import SecuritySettings
from filomesa.infrastructure.security.services import PasswordSecurityService

ARGON2ID_FIXTURE_PASSWORD = "CorrectPassword123!"
ARGON2ID_FIXTURE_HASH = (
    "$argon2id$v=19$m=19456,t=2,p=1$0GmKiqCIqI5rf+7oJAZ8tw$jYKB1aSZC7yOtbtdFwNgwUJFyIVPLPgNULJcw1mn2RA"
)
NON_ARGON2ID_FIXTURE_HASH = "$2b$12$LQv3c1yqBWVHxkd0LHAkCOY2aG1o4wBkpQm9wDM7uKx1UYpQ2PlK"


def test_hash_password_uses_argon2id_with_minimum_parameters() -> None:
    hashed = PasswordSecurityService.hash_password("CorrectPassword123!")

    assert hashed.startswith("$argon2id$v=19$m=19456,t=2,p=1$")
    assert PasswordSecurityService.verify_password("CorrectPassword123!", hashed)


def test_literal_argon2id_fixture_verifies() -> None:
    assert PasswordSecurityService.verify_password(ARGON2ID_FIXTURE_PASSWORD, ARGON2ID_FIXTURE_HASH)
    assert not PasswordSecurityService.verify_password("WrongPassword123!", ARGON2ID_FIXTURE_HASH)


def test_non_argon2id_hash_is_rejected_without_argon2_verification() -> None:
    with patch.object(
        PasswordHasher, "verify", side_effect=AssertionError("must not verify a non-Argon2id hash")
    ) as verify:
        assert not PasswordSecurityService.verify_password("CorrectPassword123!", NON_ARGON2ID_FIXTURE_HASH)
    verify.assert_not_called()


def test_full_128_character_password_is_hashed_without_truncation() -> None:
    password = "Aa1!" + "x" * 124
    changed_tail = password[:-1] + "y"

    hashed = PasswordSecurityService.hash_password(password)

    assert PasswordSecurityService.verify_password(password, hashed)
    assert not PasswordSecurityService.verify_password(changed_tail, hashed)


def test_is_strong_password_accepts_strong_and_rejects_weak_passwords() -> None:
    assert PasswordSecurityService.is_strong_password(ARGON2ID_FIXTURE_PASSWORD)
    assert not PasswordSecurityService.is_strong_password("weak")


def test_generated_default_password_is_strong_and_unique() -> None:
    first = PasswordSecurityService.generate_default_password()
    second = PasswordSecurityService.generate_default_password()

    assert len(first) == SecuritySettings.GENERATED_PASSWORD_LENGTH
    assert any(char.isalpha() for char in first)
    assert any(char.isdigit() for char in first)
    assert first != second
