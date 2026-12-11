"""User role value object."""

from enum import StrEnum


class UserRole(StrEnum):
    """User role enumeration."""

    USER = "user"
    ADMIN = "admin"
