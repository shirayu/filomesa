"""Shared `Violation` type for `test_quality` Python checkers.

Every Python checker under `scripts/lint/py/tests/` reports findings as `Violation` instances
so they share one printable format and one pass/fail contract, instead of each checker inventing
its own result shape.
"""

from __future__ import annotations

from pathlib import Path


class Violation:
    """A single lint finding at a specific file location.

    `__str__` renders as `{path}:{line}:{column} {message}`, matching the existing
    `check_raw_provider_async_for.py` convention so checker output stays greppable and
    consistent across the codebase. A plain `__slots__` class is used instead of
    `dataclasses.dataclass`: `scripts/` forbids `dataclasses.dataclass`
    (`lint:architecture:forbidden-usage:scripts`) in favor of Pydantic models at I/O
    boundaries, and this in-process value type is not an I/O boundary payload.
    """

    __slots__ = ("path", "line", "column", "message")

    def __init__(self, path: Path, line: int, column: int, message: str) -> None:
        self.path = path
        self.line = line
        self.column = column
        self.message = message

    def __str__(self) -> str:
        return f"{self.path}:{self.line}:{self.column} {self.message}"

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, Violation):
            return NotImplemented
        return (self.path, self.line, self.column, self.message) == (
            other.path,
            other.line,
            other.column,
            other.message,
        )

    def __hash__(self) -> int:
        return hash((self.path, self.line, self.column, self.message))
