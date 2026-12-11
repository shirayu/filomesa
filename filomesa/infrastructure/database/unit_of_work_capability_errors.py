"""Fail-closed Unit of Work capability errors."""

from typing import Never

from filomesa.domain.errors.codes import ServerErrorCode
from filomesa.domain.errors.exceptions import AppException


def reject_uow_capability(message: str) -> Never:
    """Reject repository access from the wrong Unit of Work capability."""
    raise AppException(ServerErrorCode.CONFIGURATION_ERROR, message)
