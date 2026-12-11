"""Setup completion request schemas shared by the API and headless CLI."""

from pydantic import BaseModel, ConfigDict, EmailStr, Field, SecretStr, field_validator

from filomesa.domain.constants import UserSettings
from filomesa.domain.value_objects.identifiers import SetupClaimGeneration
from filomesa.domain.value_objects.setup_claim import SETUP_CLAIM_TOKEN_LENGTH
from filomesa.presentation.schemas.requests.password import add_password_pattern_to_string_schema


class CompleteSetupRequest(BaseModel):
    """Same-origin browser and headless CLI request to complete setup."""

    model_config = ConfigDict(extra="forbid")

    claim_generation: SetupClaimGeneration
    claim_token: SecretStr = Field(
        min_length=SETUP_CLAIM_TOKEN_LENGTH,
        max_length=SETUP_CLAIM_TOKEN_LENGTH,
        json_schema_extra={"pattern": f"^[A-Za-z0-9_-]{{{SETUP_CLAIM_TOKEN_LENGTH}}}$"},
    )
    admin_username: str = Field(
        min_length=UserSettings.MIN_USERNAME_LENGTH, max_length=UserSettings.MAX_USERNAME_LENGTH
    )
    admin_email: EmailStr | None = None
    admin_password: SecretStr = Field(
        min_length=UserSettings.MIN_PASSWORD_LENGTH,
        max_length=UserSettings.MAX_PASSWORD_LENGTH,
        json_schema_extra=add_password_pattern_to_string_schema,
    )

    @field_validator("claim_token")
    @classmethod
    def validate_claim_token(cls, value: SecretStr) -> SecretStr:
        """Accept only the unpadded URL-safe Base64 token shape issued by setup."""
        token = value.get_secret_value()
        if (
            len(token) != SETUP_CLAIM_TOKEN_LENGTH
            or not token.isascii()
            or not all(character.isalnum() or character in "-_" for character in token)
        ):
            raise ValueError(f"claim_token must be a {SETUP_CLAIM_TOKEN_LENGTH}-character URL-safe token")
        return value


__all__ = ["CompleteSetupRequest"]
