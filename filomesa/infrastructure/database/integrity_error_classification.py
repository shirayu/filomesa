"""Classify selected PostgreSQL integrity errors as safe application errors."""

from sqlalchemy.exc import IntegrityError

from filomesa.domain.errors.codes import DatabaseErrorCode
from filomesa.domain.errors.exceptions import AppException

_POSTGRES_FOREIGN_KEY_SQLSTATE = "23503"
_POSTGRES_UNIQUE_VIOLATION_SQLSTATE = "23505"
_CLASSIFIED_UNIQUE_CONSTRAINT_NAMES = frozenset({"uq_chat_sessions_user_import_source_hash"})


def classify_integrity_error(error: IntegrityError) -> AppException | None:
    """Return a sanitized application error for the integrity failures we own."""
    if _contains_sqlstate(
        error,
        _POSTGRES_UNIQUE_VIOLATION_SQLSTATE,
        constraint_names=_CLASSIFIED_UNIQUE_CONSTRAINT_NAMES,
    ):
        return AppException(
            DatabaseErrorCode.UNIQUE_CONSTRAINT_VIOLATION,
            "Database unique constraint violation",
        )
    if _contains_sqlstate(error, _POSTGRES_FOREIGN_KEY_SQLSTATE):
        return AppException(
            DatabaseErrorCode.CONSTRAINT_VIOLATION,
            "Database constraint violation",
        )
    return None


def _matches_sqlstate(error: object, expected_sqlstate: str, *, constraint_names: frozenset[str] | None = None) -> bool:
    """Check for a SQLSTATE and, when requested, a matching constraint name."""
    if not any(getattr(error, attribute, None) == expected_sqlstate for attribute in ("sqlstate", "pgcode")):
        return False
    if constraint_names is None:
        return True
    return getattr(error, "constraint_name", None) in constraint_names


def _contains_sqlstate(
    error: BaseException,
    expected_sqlstate: str,
    *,
    constraint_names: frozenset[str] | None = None,
) -> bool:
    """Find a PostgreSQL SQLSTATE in SQLAlchemy and driver exception wrappers."""
    pending: list[object] = [error]
    visited: set[int] = set()
    while pending:
        current = pending.pop()
        current_object_key = id(current)
        if current_object_key in visited:
            continue
        visited.add(current_object_key)

        if _matches_sqlstate(current, expected_sqlstate, constraint_names=constraint_names):
            return True

        for attribute in ("orig", "__cause__", "__context__"):
            related = getattr(current, attribute, None)
            if isinstance(related, BaseException):
                pending.append(related)
    return False
