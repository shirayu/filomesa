"""Shared helpers for SQLModel database models."""

from datetime import UTC, datetime
from typing import Any

from sqlalchemy import DateTime, inspect
from sqlmodel import Column


def ensure_utc_timezone(target: Any, _context: Any) -> None:
    """Convert naive datetime fields to UTC-aware datetime after loading from database."""
    mapper = inspect(target.__class__)
    for column in mapper.columns:
        if isinstance(column.type, DateTime):
            field_value = getattr(target, column.key, None)
            if isinstance(field_value, datetime) and field_value.tzinfo is None:
                setattr(target, column.key, field_value.replace(tzinfo=UTC))


def utc_datetime_column(nullable: bool = False) -> Column[datetime]:
    """Return a timezone-aware datetime column."""
    return Column(DateTime(timezone=True), nullable=nullable)
