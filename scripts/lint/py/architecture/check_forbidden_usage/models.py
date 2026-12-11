"""Data models for forbidden usage checker."""

from __future__ import annotations

from pathlib import Path

from pydantic import BaseModel


class Violation(BaseModel):
    path: Path
    lineno: int
    col_offset: int
    message: str

    def __str__(self) -> str:
        column = self.col_offset + 1
        return f"{self.path}:{self.lineno}:{column}: {self.message}"
