"""User setting enum types."""

from enum import StrEnum


class Timezone(StrEnum):
    """Allowed timezone values for user settings."""

    LOCALTIME = "localtime"
    UTC = "UTC"


class ChatExportFormat(StrEnum):
    """Allowed chat export format values."""

    JSON = "json"
    TOML = "toml"


class ChatExportScope(StrEnum):
    """Allowed chat export scope values."""

    FULL_TREE = "full_tree"
    ACTIVE_PATH = "active_path"


class SessionOpenScrollPosition(StrEnum):
    """Scroll position to use when opening a session with persisted history."""

    TOP = "top"
    BOTTOM = "bottom"
