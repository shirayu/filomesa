"""Reasoning effort value objects."""

from enum import StrEnum


class ReasoningEffort(StrEnum):
    """Provider/API reasoning effort vocabulary."""

    NONE = "none"
    MINIMAL = "minimal"
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    XHIGH = "xhigh"
    MAX = "max"


class UserReasoningEffort(StrEnum):
    """Reasoning effort vocabulary available as a user setting."""

    NONE = ReasoningEffort.NONE
    LOW = ReasoningEffort.LOW
    MEDIUM = ReasoningEffort.MEDIUM
    HIGH = ReasoningEffort.HIGH
    MAX = ReasoningEffort.MAX
