"""Tests for filomesa package entrypoint."""

import runpy
from unittest.mock import MagicMock

import pytest

from filomesa.presentation.cli import main as cli_main


def test_python_module_entrypoint_delegates_to_cli_main(monkeypatch: pytest.MonkeyPatch) -> None:
    """python -m filomesa should delegate to presentation.cli.main.main."""
    fake_main = MagicMock(return_value=7)

    monkeypatch.setattr(cli_main, "main", fake_main)

    try:
        runpy.run_module("filomesa", run_name="__main__", alter_sys=True)
    except SystemExit as exc:
        assert exc.code == 7
    else:  # pragma: no cover - sys.exit is the expected entrypoint behavior
        raise AssertionError("filomesa.__main__ did not exit")

    fake_main.assert_called_once_with()
