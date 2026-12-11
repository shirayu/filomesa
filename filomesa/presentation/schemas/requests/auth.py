"""Authentication request schemas."""

from pydantic import BaseModel, Field, SecretStr, field_validator

from filomesa.domain.constants import UserSettings


class LoginRequest(BaseModel):
    """Login request schema with API-specific validation."""

    username: str = Field(min_length=1, max_length=UserSettings.MAX_USERNAME_LENGTH)
    password: SecretStr = Field(min_length=1)

    @field_validator("username")
    @classmethod
    def validate_username(cls, v: str) -> str:
        """Validate username format."""
        # Remove strict pattern validation to avoid 422 errors
        # Authentication failures should be handled as 401/403 errors
        return v.strip().lower()
