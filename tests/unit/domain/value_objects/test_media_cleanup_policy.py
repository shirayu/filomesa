"""Tests for media cleanup policy contracts."""

import pytest
from pydantic import ValidationError

from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.media_cleanup_policy import (
    DEFAULT_SYSTEM_MEDIA_CLEANUP_POLICY,
    MediaCleanupMode,
    MediaCleanupPolicy,
    SystemMediaCleanupPolicy,
    UserMediaCleanupPolicy,
    allowed_user_media_cleanup_modes,
    derive_effective_media_cleanup_policy,
)


def test_policy_requires_delay_only_for_delayed_mode() -> None:
    assert MediaCleanupPolicy(mode=MediaCleanupMode.NEVER).delayed_seconds is None
    assert MediaCleanupPolicy(mode=MediaCleanupMode.DELAYED, delayed_seconds=60).delayed_seconds == 60

    with pytest.raises(ValidationError, match="delayed_seconds is required"):
        MediaCleanupPolicy(mode=MediaCleanupMode.DELAYED)
    with pytest.raises(ValidationError, match="only valid"):
        MediaCleanupPolicy(mode=MediaCleanupMode.IMMEDIATE, delayed_seconds=60)


def test_system_policy_cannot_inherit() -> None:
    with pytest.raises(ValidationError, match="cannot inherit"):
        SystemMediaCleanupPolicy(mode=MediaCleanupMode.INHERIT)


@pytest.mark.parametrize(
    ("system_mode", "user_mode", "expected_mode"),
    [
        (MediaCleanupMode.NEVER, MediaCleanupMode.INHERIT, MediaCleanupMode.NEVER),
        (MediaCleanupMode.NEVER, MediaCleanupMode.NEVER, MediaCleanupMode.NEVER),
        (MediaCleanupMode.NEVER, MediaCleanupMode.IMMEDIATE, MediaCleanupMode.IMMEDIATE),
        (MediaCleanupMode.DELAYED, MediaCleanupMode.INHERIT, MediaCleanupMode.DELAYED),
        (MediaCleanupMode.DELAYED, MediaCleanupMode.NEVER, MediaCleanupMode.NEVER),
        (MediaCleanupMode.DELAYED, MediaCleanupMode.DELAYED, MediaCleanupMode.DELAYED),
        (MediaCleanupMode.DELAYED, MediaCleanupMode.IMMEDIATE, MediaCleanupMode.IMMEDIATE),
        (MediaCleanupMode.IMMEDIATE, MediaCleanupMode.INHERIT, MediaCleanupMode.IMMEDIATE),
        (MediaCleanupMode.IMMEDIATE, MediaCleanupMode.NEVER, MediaCleanupMode.NEVER),
        (MediaCleanupMode.IMMEDIATE, MediaCleanupMode.DELAYED, MediaCleanupMode.DELAYED),
        (MediaCleanupMode.IMMEDIATE, MediaCleanupMode.IMMEDIATE, MediaCleanupMode.IMMEDIATE),
    ],
)
def test_effective_policy_matrix(
    system_mode: MediaCleanupMode,
    user_mode: MediaCleanupMode,
    expected_mode: MediaCleanupMode,
) -> None:
    system_policy = SystemMediaCleanupPolicy(
        mode=system_mode,
        delayed_seconds=300 if system_mode is MediaCleanupMode.DELAYED else None,
    )
    user_policy = UserMediaCleanupPolicy(
        mode=user_mode,
        delayed_seconds=120 if user_mode is MediaCleanupMode.DELAYED else None,
    )

    effective = derive_effective_media_cleanup_policy(system_policy, user_policy)

    assert effective.mode is expected_mode


def test_delayed_user_policy_is_rejected_when_system_policy_is_never() -> None:
    with pytest.raises(AppException, match="not allowed"):
        derive_effective_media_cleanup_policy(
            SystemMediaCleanupPolicy(mode=MediaCleanupMode.NEVER),
            UserMediaCleanupPolicy(mode=MediaCleanupMode.DELAYED, delayed_seconds=60),
        )


def test_allowed_user_modes_are_contract_data() -> None:
    assert allowed_user_media_cleanup_modes(SystemMediaCleanupPolicy(mode=MediaCleanupMode.NEVER)) == (
        MediaCleanupMode.INHERIT,
        MediaCleanupMode.NEVER,
        MediaCleanupMode.IMMEDIATE,
    )
    assert allowed_user_media_cleanup_modes(
        SystemMediaCleanupPolicy(mode=MediaCleanupMode.DELAYED, delayed_seconds=300)
    ) == (
        MediaCleanupMode.INHERIT,
        MediaCleanupMode.NEVER,
        MediaCleanupMode.DELAYED,
        MediaCleanupMode.IMMEDIATE,
    )


def test_shipped_system_media_cleanup_default_keeps_unused_media_without_a_delay() -> None:
    assert DEFAULT_SYSTEM_MEDIA_CLEANUP_POLICY.mode == "never"
    assert DEFAULT_SYSTEM_MEDIA_CLEANUP_POLICY.delayed_seconds is None
