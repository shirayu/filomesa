"""Self-service user request schemas."""

from pydantic import BaseModel, ConfigDict, EmailStr, Field, SecretStr, field_validator

from filomesa.domain.constants import UserSettings
from filomesa.presentation.schemas.requests.password import add_password_pattern_to_string_schema


class UpdateMeRequest(BaseModel):
    """Optional profile fields for the authenticated user."""

    model_config = ConfigDict(extra="forbid")

    username: str | None = Field(
        default=None,
        min_length=UserSettings.MIN_USERNAME_LENGTH,
        max_length=UserSettings.MAX_USERNAME_LENGTH,
        description="New username",
    )
    email: EmailStr | None = Field(default=None, description="New email address")


class ChangePasswordRequest(BaseModel):
    """Credentials required to replace the authenticated user's password."""

    model_config = ConfigDict(extra="forbid")

    current_password: SecretStr = Field(max_length=UserSettings.MAX_PASSWORD_LENGTH, description="Current password")
    new_password: SecretStr = Field(
        min_length=UserSettings.MIN_PASSWORD_LENGTH,
        max_length=UserSettings.MAX_PASSWORD_LENGTH,
        json_schema_extra=add_password_pattern_to_string_schema,
        description="New password",
    )

    @field_validator("new_password")
    @classmethod
    def validate_new_password(cls, value: SecretStr) -> SecretStr:
        """Validate password strength without exposing its value in errors."""
        from filomesa.domain.entities.user import User

        try:
            User.validate_password_strength(value.get_secret_value())
        except ValueError as exc:
            raise ValueError(str(exc)) from exc
        return value
