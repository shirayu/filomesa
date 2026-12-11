"""User notification settings value object."""

from pydantic import BaseModel, ConfigDict, Field

from filomesa.domain.constants import UserSettingDefaults


class NotificationSettings(BaseModel):
    """Per-user display and history settings for the notification system."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    show_success_toasts: bool = True
    show_info_toasts: bool = True
    record_success_history: bool = False
    record_info_history: bool = False
    workflow_notifications_enabled: bool = True
    save_error_context: bool = True
    history_max_items: int = Field(
        default=UserSettingDefaults.DEFAULT_NOTIFICATION_HISTORY_MAX_ITEMS,
        ge=UserSettingDefaults.MIN_NOTIFICATION_HISTORY_MAX_ITEMS,
        le=UserSettingDefaults.MAX_NOTIFICATION_HISTORY_MAX_ITEMS,
        description=(
            "Maximum number of items retained in the in-memory notification history "
            f"({UserSettingDefaults.MIN_NOTIFICATION_HISTORY_MAX_ITEMS}-"
            f"{UserSettingDefaults.MAX_NOTIFICATION_HISTORY_MAX_ITEMS})"
        ),
    )


class NotificationSettingsUpdate(BaseModel):
    """Partial update payload for NotificationSettings."""

    model_config = ConfigDict(extra="forbid", validate_assignment=True)

    show_success_toasts: bool | None = None
    show_info_toasts: bool | None = None
    record_success_history: bool | None = None
    record_info_history: bool | None = None
    workflow_notifications_enabled: bool | None = None
    save_error_context: bool | None = None
    history_max_items: int | None = Field(
        default=None,
        ge=UserSettingDefaults.MIN_NOTIFICATION_HISTORY_MAX_ITEMS,
        le=UserSettingDefaults.MAX_NOTIFICATION_HISTORY_MAX_ITEMS,
    )

    def to_domain(self, existing: NotificationSettings) -> NotificationSettings:
        """Merge this partial update onto an existing NotificationSettings."""
        updates = {field: value for field, value in self.model_dump().items() if value is not None}
        return existing.model_copy(update=updates)
