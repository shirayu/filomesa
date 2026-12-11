"""Production-caller parity: API and CLI must drive the identical use case contract."""

from __future__ import annotations

import ast
from pathlib import Path


def _call_names(source_path: Path) -> set[str]:
    tree = ast.parse(source_path.read_text(encoding="utf-8"))
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            names.add(node.func.id)
    return names


def test_api_and_cli_both_construct_the_shared_complete_setup_request() -> None:
    api_source = Path("filomesa/presentation/setup_server/router.py")
    cli_source = Path("filomesa/presentation/cli/setup/complete.py")

    api_calls = _call_names(api_source)
    cli_calls = _call_names(cli_source)

    assert "CompleteSetupUseCase" in api_calls
    assert "CompleteSetupUseCase" in cli_calls
    assert "CompleteSetupUseCaseRequest" in api_calls
    assert "CompleteSetupUseCaseRequest" in cli_calls


def test_api_and_cli_both_import_from_the_same_use_case_module() -> None:
    api_source = Path("filomesa/presentation/setup_server/router.py").read_text(encoding="utf-8")
    cli_source = Path("filomesa/presentation/cli/setup/complete.py").read_text(encoding="utf-8")

    module = "filomesa.usecase.setup.complete_setup"
    assert module in api_source
    assert module in cli_source


def test_cli_claim_command_and_dev_bootstrap_script_share_the_issue_claim_use_case() -> None:
    cli_source = Path("filomesa/presentation/cli/setup/claim.py").read_text(encoding="utf-8")
    script_source = Path("scripts/tools/dev_setup_bootstrap.py").read_text(encoding="utf-8")

    module = "filomesa.usecase.setup.issue_claim"
    assert module in cli_source
    assert module in script_source
