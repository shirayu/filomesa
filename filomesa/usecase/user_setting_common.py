"""Shared response type and construction for GetUserSettingUseCase and UpdateUserSettingUseCase."""

from filomesa.domain.services.image_resize_policy import derive_effective_resize
from filomesa.domain.value_objects.identifiers import ByteSize, DurationSeconds
from filomesa.domain.value_objects.media_cleanup_policy import (
    DEFAULT_SYSTEM_MEDIA_CLEANUP_POLICY,
    MediaCleanupMode,
    MediaCleanupPolicy,
    SystemMediaCleanupPolicy,
    allowed_user_media_cleanup_modes,
)
from filomesa.domain.value_objects.system_config import ClientImageResizePolicy, MediaSettings
from filomesa.domain.value_objects.user_setting import UserSetting
from filomesa.usecase.common.types import UseCaseResponse


def retention_hours(pending_retention_seconds: DurationSeconds) -> int:
    """Convert pending attachment retention seconds to whole hours, at least 1."""
    return max(1, pending_retention_seconds // 3600)


class UserSettingSnapshotResponse(UseCaseResponse):
    """Full user setting snapshot shared by the get and update responses."""

    setting: UserSetting
    client_image_resize_policy: ClientImageResizePolicy
    client_image_resize_effective: bool
    client_image_resize_max_side_px: int
    client_image_resize_max_bytes: ByteSize
    client_image_resize_avif_quality_ratio: float
    message_text_max_bytes: ByteSize
    temporary_attachment_retention_hours: int
    media_cleanup_policy_admin: SystemMediaCleanupPolicy = DEFAULT_SYSTEM_MEDIA_CLEANUP_POLICY
    media_cleanup_policy_effective: MediaCleanupPolicy = MediaCleanupPolicy(mode=MediaCleanupMode.NEVER)
    media_cleanup_policy_allowed_modes: tuple[MediaCleanupMode, ...] = (
        MediaCleanupMode.INHERIT,
        MediaCleanupMode.NEVER,
        MediaCleanupMode.IMMEDIATE,
    )


def build_user_setting_snapshot[ResponseT: UserSettingSnapshotResponse](
    response_type: type[ResponseT],
    *,
    setting: UserSetting,
    media: MediaSettings,
    pending_retention_seconds: DurationSeconds,
    system_policy: SystemMediaCleanupPolicy,
    effective_media_cleanup_policy: MediaCleanupPolicy,
) -> ResponseT:
    """Construct a snapshot response; callers resolve the effective cleanup policy themselves."""
    return response_type(
        setting=setting,
        client_image_resize_policy=media.client_image_resize_policy,
        client_image_resize_effective=derive_effective_resize(
            media.client_image_resize_policy, setting.attachments.client_image_resize_enabled
        ),
        client_image_resize_max_side_px=media.client_image_resize_max_side_px,
        client_image_resize_max_bytes=media.client_image_resize_max_bytes,
        client_image_resize_avif_quality_ratio=media.client_image_resize_avif_quality_ratio,
        message_text_max_bytes=media.message_text_max_bytes,
        temporary_attachment_retention_hours=retention_hours(pending_retention_seconds),
        media_cleanup_policy_admin=system_policy,
        media_cleanup_policy_effective=effective_media_cleanup_policy,
        media_cleanup_policy_allowed_modes=allowed_user_media_cleanup_modes(system_policy),
    )
