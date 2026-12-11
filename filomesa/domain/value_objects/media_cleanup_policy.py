"""Media cleanup policy value objects and effective-policy rules."""

from enum import StrEnum
from typing import Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from filomesa.domain.errors.codes import ValidationErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.identifiers import DurationSeconds


class MediaCleanupMode(StrEnum):
    """Supported media cleanup policy modes."""

    INHERIT = "inherit"
    NEVER = "never"
    DELAYED = "delayed"
    IMMEDIATE = "immediate"


class MediaCleanupPolicy(BaseModel):
    """A cleanup mode and its optional delayed-cleanup interval."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    mode: MediaCleanupMode
    delayed_seconds: DurationSeconds | None = Field(default=None, ge=1)

    @model_validator(mode="after")
    def validate_delay(self) -> Self:
        """Require a delay only for delayed cleanup."""
        if self.mode is MediaCleanupMode.DELAYED and self.delayed_seconds is None:
            raise ValueError("delayed_seconds is required for delayed cleanup")
        if self.mode is not MediaCleanupMode.DELAYED and self.delayed_seconds is not None:
            raise ValueError("delayed_seconds is only valid for delayed cleanup")
        return self


class SystemMediaCleanupPolicy(MediaCleanupPolicy):
    """Administrator-owned policy, which cannot inherit another policy."""

    @model_validator(mode="after")
    def reject_inherit(self) -> Self:
        """Require the system policy to be explicit."""
        if self.mode is MediaCleanupMode.INHERIT:
            raise ValueError("system media cleanup policy cannot inherit")
        return self


# Shipped default of the administrator policy; the model is frozen, so sharing one instance is safe.
DEFAULT_SYSTEM_MEDIA_CLEANUP_POLICY = SystemMediaCleanupPolicy(mode=MediaCleanupMode.NEVER)


class UserMediaCleanupPolicy(MediaCleanupPolicy):
    """User-owned policy, with inherit selecting the administrator default."""


def derive_effective_media_cleanup_policy(
    system_policy: SystemMediaCleanupPolicy,
    user_policy: UserMediaCleanupPolicy,
) -> MediaCleanupPolicy:
    """Resolve one user's policy against the administrator policy.

    ``immediate`` is an explicit user deletion setting and is always honored,
    including when the scheduled system cleanup policy is ``never``. Delayed
    automatic cleanup requires a system policy that permits scheduled cleanup.
    """
    if user_policy.mode is MediaCleanupMode.INHERIT:
        return system_policy
    if user_policy.mode is MediaCleanupMode.IMMEDIATE:
        return user_policy
    if user_policy.mode is MediaCleanupMode.DELAYED and system_policy.mode is MediaCleanupMode.NEVER:
        raise AppException(
            ValidationErrorCode.FIELD_INVALID,
            "delayed user cleanup is not allowed when system cleanup is never",
        )
    return user_policy


def allowed_user_media_cleanup_modes(system_policy: SystemMediaCleanupPolicy) -> tuple[MediaCleanupMode, ...]:
    """Return the user modes that can be persisted for a system policy."""
    if system_policy.mode is MediaCleanupMode.NEVER:
        return (MediaCleanupMode.INHERIT, MediaCleanupMode.NEVER, MediaCleanupMode.IMMEDIATE)
    return (
        MediaCleanupMode.INHERIT,
        MediaCleanupMode.NEVER,
        MediaCleanupMode.DELAYED,
        MediaCleanupMode.IMMEDIATE,
    )
