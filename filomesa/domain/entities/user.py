"""User domain entity."""

from datetime import datetime
from typing import Self

from pydantic import BaseModel, EmailStr, field_validator

from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.identifiers import UserId
from filomesa.domain.value_objects.user_credentials import ensure_password_strength, normalize_username
from filomesa.domain.value_objects.user_role import UserRole


class User(BaseModel):
    """User domain entity.

    Mutable entity: state-changing methods mutate in place and return self for chaining.
    """

    id: UserId | None = None
    username: str
    email: EmailStr | None = None
    role: UserRole = UserRole.USER
    is_active: bool = True
    token_version: int = 0
    created_at: datetime | None = None
    expires_at: datetime | None = None

    @field_validator("username")
    @classmethod
    def validate_username(cls, v: str) -> str:
        """Validate username format and length."""
        try:
            return normalize_username(v)
        except AppException as exc:
            raise ValueError(exc.message or exc.error_code.value) from exc

    @classmethod
    def normalize_username(cls, username: str) -> str:
        """Normalize username using shared validation rules."""
        return normalize_username(username)

    def is_admin(self) -> bool:
        """Check if user has admin role."""
        return self.role == UserRole.ADMIN

    def is_regular_user(self) -> bool:
        """Check if user has regular user role."""
        return self.role == UserRole.USER

    def can_manage_users(self) -> bool:
        """Check if user can manage other users."""
        return self.is_admin()

    def can_create_api_keys(self) -> bool:
        """Check if user can create API keys."""
        return self.is_active

    def is_active_at(self, now: datetime) -> bool:
        """Return whether the user is active at the supplied database time."""
        return self.is_active and (self.expires_at is None or self.expires_at > now)

    def increment_token_version(self) -> Self:
        """Increment token version to invalidate all existing tokens."""
        self.token_version += 1
        return self

    def activate(self) -> Self:
        """Activate the user."""
        self.is_active = True
        return self

    def deactivate(self) -> Self:
        """Deactivate the user."""
        self.is_active = False
        return self

    def change_role(self, new_role: UserRole) -> Self:
        """Change user role."""
        self.role = new_role
        return self

    def update_email(self, new_email: EmailStr | None) -> Self:
        """Update user email."""
        self.email = new_email
        return self

    @classmethod
    def validate_email(cls, email: EmailStr | None) -> EmailStr | None:
        """Validate email format according to business rules."""
        if email is None:
            return None

        # Currently relies on Pydantic EmailStr validation
        # Future: Add domain-specific validation (e.g., allowed domains)
        return email

    @classmethod
    def validate_password_strength(cls, password: str) -> None:
        """Validate password strength according to business rules."""
        try:
            ensure_password_strength(password)
        except AppException as exc:
            raise ValueError(exc.message or exc.error_code.value) from exc
