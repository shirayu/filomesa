"""Provider request patch mode value object."""

from enum import StrEnum


class ProviderRequestPatchMode(StrEnum):
    """How provider request patch messages should be applied."""

    APPEND = "append"
    REPLACE = "replace"
