"""Setup security boundary response schemas."""

from pydantic import BaseModel

from filomesa.domain.value_objects.installation import InstallationStatus


class SetupStatusResponse(BaseModel):
    """Public setup status; never exposes claim existence or attempt counts."""

    installation_status: InstallationStatus


class CompleteSetupResponse(BaseModel):
    """Non-secret confirmation returned after a successful completion."""

    admin_username: str


__all__ = ["CompleteSetupResponse", "SetupStatusResponse"]
