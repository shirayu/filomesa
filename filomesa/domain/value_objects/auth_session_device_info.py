"""Auth session device information record."""

from datetime import datetime

from pydantic import BaseModel

from filomesa.domain.value_objects.identifiers import RefreshTokenFamilyId


class AuthSessionDeviceInfo(BaseModel):
    """Device label captured once for a refresh-token family."""

    token_family_id: RefreshTokenFamilyId
    device_label: str | None
    created_at: datetime
