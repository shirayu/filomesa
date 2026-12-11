"""ApiKey domain entity."""

from datetime import UTC, datetime
from typing import Self

from pydantic import BaseModel, field_validator

from filomesa.domain.constants import ApiKeySettings
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.api_key import HashedApiKey, normalize_api_key_name
from filomesa.domain.value_objects.identifiers import ApiKeyId, UserId
from filomesa.domain.value_objects.user_role import UserRole


class ApiKey(BaseModel):
    id: ApiKeyId | None = None
    name: str
    scope: UserRole
    hashed_key: HashedApiKey | None = None
    is_active: bool = True
    last_used_at: datetime | None = None
    expires_at: datetime | None = None
    created_at: datetime | None = None
    created_by: UserId

    @field_validator("name")
    @classmethod
    def validate_name(cls, v: str) -> str:
        """Validate API key name format and length."""
        try:
            return normalize_api_key_name(v)
        except AppException as exc:
            raise ValueError(exc.message or exc.error_code.value) from exc

    def is_expired(self) -> bool:
        """Check if API key is expired."""
        if self.expires_at is None:
            return False
        return datetime.now(UTC) > self.expires_at

    def is_valid(self) -> bool:
        """Check if API key is valid (active and not expired)."""
        return self.is_active and not self.is_expired()

    def deactivate(self) -> Self:
        """Deactivate the API key."""
        self.is_active = False
        return self

    def activate(self) -> Self:
        """Activate the API key."""
        self.is_active = True
        return self

    def update_last_used(self) -> Self:
        """Update last used timestamp."""
        self.last_used_at = datetime.now(UTC)
        return self

    def has_admin_scope(self) -> bool:
        """Check if API key has admin scope."""
        return self.scope == UserRole.ADMIN

    def has_user_scope(self) -> bool:
        """Check if API key has user scope."""
        return self.scope == UserRole.USER

    def can_access_admin_endpoints(self) -> bool:
        """Check if API key can access admin endpoints."""
        return self.is_valid() and self.has_admin_scope()

    def can_access_user_endpoints(self) -> bool:
        """Check if API key can access user endpoints."""
        return self.is_valid() and (self.has_admin_scope() or self.has_user_scope())

    def rename(self, new_name: str) -> Self:
        """Rename the API key."""
        try:
            validated_name = normalize_api_key_name(new_name)
        except AppException as exc:
            raise ValueError(exc.message or exc.error_code.value) from exc
        self.name = validated_name
        return self

    def can_be_created_by_user(self, user_role: UserRole) -> bool:
        """Check if this API key scope can be created by the given user role."""
        # Only admin users can create admin-scoped API keys
        return self.scope != UserRole.ADMIN or user_role == UserRole.ADMIN

    @classmethod
    def validate_user_key_limit(cls, current_count: int, max_keys: int | None = None) -> None:
        """Validate that the user hasn't exceeded their API key limit."""
        limit = max_keys or ApiKeySettings.MAX_KEYS_PER_USER
        if current_count >= limit:
            raise ValueError(f"Maximum of {limit} API keys per user exceeded")
