"""Unit of Work wiring that keeps password reset out of non-operator transactions."""

from typing import Any

from filomesa.infrastructure.database.unit_of_work_capability_errors import reject_uow_capability


class OperatorPasswordResetAccessMixin:
    """Reject password reset unless the operator composition root overrides it."""

    @property
    def operator_password_reset(self) -> Any:
        return reject_uow_capability("Operator password reset requires the operator composition root")


__all__ = ["OperatorPasswordResetAccessMixin"]
