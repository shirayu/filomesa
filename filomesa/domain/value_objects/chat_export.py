"""User-owned chat export default settings."""

from pydantic import BaseModel, ConfigDict

from filomesa.domain.value_objects.user_setting_enums import ChatExportFormat, ChatExportScope


class ChatExportSettings(BaseModel):
    """Default chat export format, scope, and media inclusion."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    chat_export_format: ChatExportFormat = ChatExportFormat.TOML
    chat_export_scope: ChatExportScope = ChatExportScope.FULL_TREE
    chat_export_include_media: bool = False
