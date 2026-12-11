"""Tests for the operator-only password reset capability boundary."""

import pytest

from filomesa.infrastructure.database.operator_password_reset_access import OperatorPasswordResetAccessMixin


def test_password_reset_is_rejected_outside_the_operator_composition_root() -> None:
    with pytest.raises(Exception, match="operator composition root"):
        _ = OperatorPasswordResetAccessMixin().operator_password_reset
