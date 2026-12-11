"""Tests for notification settings value objects."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from filomesa.domain.value_objects.notification_settings import NotificationSettings, NotificationSettingsUpdate


def test_notification_settings_defaults() -> None:
    settings = NotificationSettings()

    assert settings.show_success_toasts is True
    assert settings.show_info_toasts is True
    assert settings.record_success_history is False
    assert settings.record_info_history is False
    assert settings.workflow_notifications_enabled is True
    assert settings.save_error_context is True
    assert settings.history_max_items == 50


def test_notification_settings_is_frozen() -> None:
    settings = NotificationSettings()

    with pytest.raises(ValidationError):
        settings.show_success_toasts = False


def test_notification_settings_rejects_unknown_fields() -> None:
    with pytest.raises(ValidationError):
        NotificationSettings(unknown_field=True)  # pyright: ignore[reportCallIssue]  # extra="forbid" rejection


def test_notification_settings_rejects_history_max_items_out_of_range() -> None:
    with pytest.raises(ValidationError):
        NotificationSettings(history_max_items=1)

    with pytest.raises(ValidationError):
        NotificationSettings(history_max_items=1000)


def test_notification_settings_update_to_domain_merges_only_set_fields() -> None:
    existing = NotificationSettings(show_success_toasts=False, record_success_history=True, history_max_items=100)

    update = NotificationSettingsUpdate(show_info_toasts=False, record_info_history=True)
    merged = update.to_domain(existing)

    assert merged.show_info_toasts is False
    assert merged.show_success_toasts is False
    assert merged.record_success_history is True
    assert merged.record_info_history is True
    assert merged.history_max_items == 100
    assert merged.workflow_notifications_enabled is True


def test_notification_settings_update_empty_keeps_existing() -> None:
    existing = NotificationSettings(show_success_toasts=False)

    merged = NotificationSettingsUpdate().to_domain(existing)

    assert merged == existing
