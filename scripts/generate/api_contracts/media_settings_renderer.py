"""Render media setting bounds and defaults for frontend contracts."""

from filomesa.domain.constants import MediaSettingsDefaults
from filomesa.domain.value_objects.system_config import MediaSettings


def render_media_setting_contracts() -> list[str]:
    """Render constraints from the settings model and its owning defaults."""
    field_info = MediaSettings.model_fields["small_image_quality"]
    minimum = next(
        (
            value
            for metadata in field_info.metadata
            if isinstance((value := getattr(metadata, "ge", None)), int | float)
        ),
        None,
    )
    maximum = next(
        (
            value
            for metadata in field_info.metadata
            if isinstance((value := getattr(metadata, "le", None)), int | float)
        ),
        None,
    )
    if minimum is None or maximum is None:
        raise ValueError("MediaSettings.small_image_quality must define both inclusive bounds")
    return [
        "export const IMAGE_QUALITY_CONSTRAINTS = {",
        f"  min: {minimum},",
        f"  max: {maximum},",
        "} as const;",
        "",
        f"export const ADMIN_MEDIA_LIST_DEFAULT_LIMIT = {MediaSettingsDefaults.ADMIN_MEDIA_LIST_LIMIT} as const;",
        "",
    ]
