"""Tests for startup recovery wiring composition."""

import pytest

from filomesa.presentation import recovery_sweep


def test_startup_recovery_wiring_is_valid_when_all_composition_points_are_callable() -> None:
    assert recovery_sweep.check_startup_recovery_wiring() is True


def test_startup_recovery_wiring_is_invalid_when_a_composition_point_is_missing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(recovery_sweep, "run_startup_recovery_sweep", None)

    assert recovery_sweep.check_startup_recovery_wiring() is False
