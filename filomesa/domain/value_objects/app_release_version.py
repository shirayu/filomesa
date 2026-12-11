"""Canonical calendar-based version for application releases."""

from datetime import date
from functools import total_ordering
from typing import Self

from pydantic import BaseModel, ConfigDict, model_validator

from filomesa.domain.errors.codes import ValidationErrorCode
from filomesa.domain.errors.exceptions import AppException


def _invalid(message: str) -> AppException:
    return AppException(ValidationErrorCode.FIELD_INVALID, message)


@total_ordering
class AppReleaseVersion(BaseModel):
    """A stable release identified by UTC calendar date and same-day sequence."""

    model_config = ConfigDict(frozen=True)

    year: int
    month: int
    day: int
    sequence: int

    @model_validator(mode="after")
    def _validate_calendar_fields(self) -> Self:
        if self.year < 1 or self.year > 9999 or self.sequence < 1:
            raise _invalid("application release version has an invalid year or sequence")
        try:
            date(self.year, self.month, self.day)
        except ValueError as exc:
            raise _invalid("application release version has an invalid calendar date") from exc
        return self

    @classmethod
    def parse(cls, value: str) -> AppReleaseVersion:
        """Parse only canonical ``YYYY.M.D.N`` release text."""
        parts = value.split(".")
        if len(parts) != 4:
            raise _invalid("application release version must use YYYY.M.D.N")
        year_text, month_text, day_text, sequence_text = parts
        if len(year_text) != 4 or not year_text.isascii() or not year_text.isdecimal():
            raise _invalid("application release year must contain four ASCII digits")
        numeric_parts = (month_text, day_text, sequence_text)
        if any(not part or not part.isascii() or not part.isdecimal() for part in numeric_parts):
            raise _invalid("application release version components must be ASCII decimal numbers")
        if any(len(part) > 1 and part.startswith("0") for part in numeric_parts):
            raise _invalid("application release version components must not have leading zeroes")
        try:
            year, month, day, sequence = (int(part) for part in parts)
        except ValueError as exc:
            raise _invalid("application release version contains an oversized number") from exc
        return cls(year=year, month=month, day=day, sequence=sequence)

    def __str__(self) -> str:
        return f"{self.year:04d}.{self.month}.{self.day}.{self.sequence}"

    def __lt__(self, other: object) -> bool:
        if not isinstance(other, AppReleaseVersion):
            return NotImplemented
        return (self.year, self.month, self.day, self.sequence) < (
            other.year,
            other.month,
            other.day,
            other.sequence,
        )
