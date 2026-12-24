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


DEFAULT_SELECTABLE_REASONING_EFFORTS: tuple[ReasoningEffort, ...] = (
    ReasoningEffort.NONE,
    ReasoningEffort.LOW,
    ReasoningEffort.MEDIUM,
    ReasoningEffort.HIGH,
    ReasoningEffort.MAX,
)
"""Levels a selector offers when a model declares no effort list."""
