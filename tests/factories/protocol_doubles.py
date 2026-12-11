"""Typed test doubles for protocol and interaction-boundary tests."""

from __future__ import annotations

from unittest.mock import create_autospec


def make_typed_double[DoubleT](spec: type[DoubleT], /, **attributes: object) -> DoubleT:
    """Create an autospecced interaction double with a statically typed result."""
    double = create_autospec(spec, instance=True)
    for name, value in attributes.items():
        setattr(double, name, value)
    return double


__all__ = ["make_typed_double"]
