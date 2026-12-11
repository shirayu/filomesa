"""Render nested TypeScript values used by setting contract defaults."""

from __future__ import annotations

import json
import uuid
from typing import Any, cast

from filomesa.domain.value_objects.system_config import MediaSettings
from filomesa.domain.value_objects.user_setting import UserSetting

_USER_SETTING_BYTE_SIZE_FIELDS = frozenset(
    {
        "client_image_resize_max_bytes",
        "message_text_max_bytes",
    }
)


def render_setting_value(value: Any, *, key: str | None = None) -> str:
    """Render setting defaults while preserving semantic byte-size brands."""
    if key in {"min_bytes", "max_bytes", "long_text_paste_auto_attach_threshold_bytes"} and isinstance(value, int):
        return f"trustedByteSize({value})"
    if isinstance(value, dict):
        mapping = cast(dict[str, Any], value)
        items = [
            f"{json.dumps(str(child_key))}: {render_setting_value(child_value, key=str(child_key))}"
            for child_key, child_value in sorted(mapping.items(), key=lambda item: str(item[0]))
        ]
        return "{" + ", ".join(items) + "}"
    if isinstance(value, list):
        items = cast(list[Any], value)
        return "[" + ", ".join(render_setting_value(item) for item in items) + "]"
    return json.dumps(value, ensure_ascii=True, sort_keys=True)


def render_user_setting_defaults() -> list[str]:
    """Render generated defaults from the grouped user setting domain model."""
    domain_setting = UserSetting(user_id=uuid.UUID(int=0)).model_dump(mode="json", exclude={"user_id"})
    group_names = ("display", "chat", "attachments", "notifications", "media_cleanup", "model_runtime")
    setting: dict[str, object] = {
        "settings": {name: domain_setting[name] for name in group_names},
        "model_preferences": domain_setting["model_preferences"],
        "model_label_definitions": domain_setting["model_label_definitions"],
        "model_label_group_definitions": domain_setting["model_label_group_definitions"],
    }
    media_settings = MediaSettings()
    setting.update(
        {
            "client_image_resize_policy": media_settings.client_image_resize_policy.value,
            "client_image_resize_effective": True,
            "client_image_resize_max_side_px": media_settings.client_image_resize_max_side_px,
            "client_image_resize_max_bytes": media_settings.client_image_resize_max_bytes,
            "client_image_resize_avif_quality_ratio": media_settings.client_image_resize_avif_quality_ratio,
            "message_text_max_bytes": media_settings.message_text_max_bytes,
        }
    )

    lines = [
        "export type UserSettingContractDefaults = "
        'Omit<UserSettingResponse, "client_image_resize_max_bytes" | '
        '"message_text_max_bytes" | '
        '"temporary_attachment_retention_hours" | "settings"> & {',
        "  client_image_resize_max_bytes: ByteSize;",
        "  message_text_max_bytes: ByteSize;",
        '  settings: Omit<UserSettingsResponseGroups, "attachments"> & {',
        '    attachments: Omit<AttachmentsSettingsGroup, "long_text_paste_auto_attach_threshold_bytes"> & {',
        "      long_text_paste_auto_attach_threshold_bytes: ByteSize;",
        "    };",
        "  };",
        "};",
        "",
        "export const USER_SETTING_DEFAULTS = {",
    ]
    for key, value in setting.items():
        rendered_value = (
            f"trustedByteSize({value})"
            if key in _USER_SETTING_BYTE_SIZE_FIELDS
            else render_setting_value(value, key=key)
        )
        lines.append(f"  {key}: {rendered_value},")
    lines.extend(["} satisfies UserSettingContractDefaults;", ""])
    return lines
