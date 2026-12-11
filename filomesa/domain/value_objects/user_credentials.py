"""User credentials value object."""

from pydantic import BaseModel, EmailStr, Field, ValidationError, field_validator

from filomesa.domain.constants import PasswordValidationSettings, UsernameValidationSettings, UserSettings
from filomesa.domain.errors.codes import ValidationErrorCode
from filomesa.domain.errors.exceptions import AppException


def normalize_username(raw_username: str) -> str:
    """Normalize username while validating business constraints."""
    if not raw_username or not raw_username.strip():
        raise AppException(ValidationErrorCode.FIELD_REQUIRED, "Username cannot be empty")

    username = raw_username.strip()

    if len(username) < UserSettings.MIN_USERNAME_LENGTH:
        raise AppException(
            ValidationErrorCode.FIELD_INVALID,
            f"Username must be at least {UserSettings.MIN_USERNAME_LENGTH} characters",
        )
    if len(username) > UserSettings.MAX_USERNAME_LENGTH:
        raise AppException(
            ValidationErrorCode.FIELD_INVALID,
            f"Username must not exceed {UserSettings.MAX_USERNAME_LENGTH} characters",
        )

    allowed_special_chars = UsernameValidationSettings.ALLOWED_SPECIAL_CHARS
    for char in username:
        if not (char.isalnum() or char in allowed_special_chars):
            raise AppException(
                ValidationErrorCode.FIELD_INVALID,
                f"Username must contain only alphanumeric characters and {allowed_special_chars}",
            )

    forbidden_chars = UsernameValidationSettings.FORBIDDEN_START_END_CHARS
    if username[0] in forbidden_chars or username[-1] in forbidden_chars:
        raise AppException(
            ValidationErrorCode.FIELD_INVALID,
            f"Username cannot start or end with {forbidden_chars}",
        )

    return username.lower()


def ensure_password_strength(password: str) -> None:
    """Validate password strength requirements."""
    errors: list[str] = []

    if len(password) < UserSettings.MIN_PASSWORD_LENGTH:
        errors.append(f"Password must be at least {UserSettings.MIN_PASSWORD_LENGTH} characters long")
    elif len(password) > UserSettings.MAX_PASSWORD_LENGTH:
        errors.append(f"Password must not exceed {UserSettings.MAX_PASSWORD_LENGTH} characters")

    if not all("\x20" <= char <= "\x7e" for char in password):
        errors.append("Password must contain only printable ASCII characters")

    has_upper = sum("A" <= char <= "Z" for char in password) >= PasswordValidationSettings.MIN_UPPERCASE
    has_lower = sum("a" <= char <= "z" for char in password) >= PasswordValidationSettings.MIN_LOWERCASE
    has_digit = sum("0" <= char <= "9" for char in password) >= PasswordValidationSettings.MIN_DIGITS

    special_chars = PasswordValidationSettings.SPECIAL_CHARS
    has_special = sum(c in special_chars for c in password) >= PasswordValidationSettings.MIN_SPECIAL_CHARS

    missing_requirements: list[str] = []
    if not has_upper:
        missing_requirements.append("uppercase letter")
    if not has_lower:
        missing_requirements.append("lowercase letter")
    if not has_digit:
        missing_requirements.append("digit")
    if not has_special:
        missing_requirements.append(f"special character ({special_chars})")

    if missing_requirements:
        requirements = ", ".join(missing_requirements)
        errors.append(f"Password must contain at least one {requirements}")

    if errors:
        raise AppException(ValidationErrorCode.PASSWORD_WEAK, " ".join(errors))


class UserCredentials(BaseModel):
    """Immutable user credentials value object.

    Contains validation rules and business logic for user credentials.
    Immutable by design - cannot be modified after creation.
    """

    username: str = Field(min_length=3, max_length=50)
    password: str = Field(min_length=8, max_length=128)
    email: EmailStr | None = None

    model_config = {"frozen": True}  # Makes the object immutable

    @field_validator("username")
    @classmethod
    def validate_username(cls, value: str) -> str:
        """Validate username format using unified constraints."""
        try:
            return normalize_username(value)
        except AppException as exc:
            raise ValueError(exc.message or exc.error_code.value) from exc

    @field_validator("password")
    @classmethod
    def validate_password(cls, value: str) -> str:
        """Validate password strength using unified constraints."""
        try:
            ensure_password_strength(value)
        except AppException as exc:
            raise ValueError(exc.message or exc.error_code.value) from exc
        return value

    def is_valid(self) -> bool:
        """Validate credentials, raising AppException on failure."""
        try:
            type(self).model_validate(self.model_dump())
        except ValidationError as exc:
            raise AppException(ValidationErrorCode.FIELD_INVALID, str(exc)) from exc
        return True

    def has_email(self) -> bool:
        """Check if email is provided."""
        return self.email is not None
