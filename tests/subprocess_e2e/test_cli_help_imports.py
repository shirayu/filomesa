from tests.subprocess_e2e.server_process import run_cli_help_import_probe


def test_cli_help_does_not_import_application_runtime() -> None:
    completed = run_cli_help_import_probe()

    assert completed.returncode == 0, completed.stderr
    assert "usage: filomesa" in completed.stdout
