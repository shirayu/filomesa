"""Workflow interaction kind and component enums."""

from __future__ import annotations

from enum import StrEnum


class InteractionKind(StrEnum):
    """Interaction kind vocabulary."""

    ACTION = "action"
    DISPLAY = "display"
    CONFIRMATION = "confirmation"
    SELECTION = "selection"
    INPUT = "input"


class InteractionComponent(StrEnum):
    """Interaction component vocabulary."""

    BUTTON = "button"
    BUTTON_GROUP = "button_group"
    NOTICE = "notice"
    TEXT_INPUT = "text_input"


class InteractionVariant(StrEnum):
    """Button variant vocabulary for workflow interactions."""

    PRIMARY = "primary"
    SECONDARY = "secondary"
    DESTRUCTIVE = "destructive"
