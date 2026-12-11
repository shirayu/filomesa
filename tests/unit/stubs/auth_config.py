"""Stub implementations for AuthConfigInterface usage in tests."""

from pydantic import BaseModel, ConfigDict

from filomesa.domain.value_objects.identifiers import DurationSeconds


class StubAuthConfig(BaseModel):
    """Simple AuthConfig stub exposing auth lifetime settings."""

    model_config = ConfigDict(arbitrary_types_allowed=True)

    access_session_expire_seconds: DurationSeconds = 1800
    refresh_token_expire_seconds: DurationSeconds = 2592000
