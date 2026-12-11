"""Enumeration types for architecture checker."""

from enum import StrEnum


class LayerType(StrEnum):
    """Enumeration of Clean Architecture layer types."""

    DOMAIN = "domain"
    USECASE = "usecase"
    INFRASTRUCTURE = "infrastructure"
    PRESENTATION = "presentation"
    APPLICATION = "application"
    EXTERNAL = "external"
    STANDARD_LIBRARY = "standard_library"
    UNKNOWN = "unknown"
