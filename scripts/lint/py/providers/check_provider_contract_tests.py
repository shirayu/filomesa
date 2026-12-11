"""Verify that every LLM provider has a stalled-stream contract test class.

When a new provider is added (a class implementing LLMProviderInterface in
filomesa/infrastructure/providers/), a corresponding contract test class must
exist in the contract test file.  This prevents silent regressions where a new
provider ships without the mandatory stall/timeout coverage.

Each matched contract class must include at least one stalled-read test and one
cancellation/close test.

Contract test class naming convention:
    Test<ProviderClassName>StalledStreamContract

For example:
    OpenAICompatibleProvider  →  TestOpenAICompatibleProviderStalledStreamContract
"""

from __future__ import annotations

import ast
import sys
from pathlib import Path


def _repo_root() -> Path:
    path = Path(__file__).resolve()
    scripts_index = path.parts.index("scripts")
    return Path(*path.parts[:scripts_index])


PROVIDERS_DIR = Path("filomesa/infrastructure/providers")
CONTRACT_TEST_FILE = Path("tests/unit/infrastructure/providers/test_streaming_contract.py")

# Provider interface name to look for
PROVIDER_INTERFACE = "LLMProviderInterface"

# Provider classes tested indirectly through their handler class.
# Maps provider class name → keyword that must appear in a contract test class name.
# The keyword is matched against test class names containing "StalledStream" or "Contract".
HANDLER_TESTED_PROVIDERS: dict[str, str] = {
    "OpenAICompatibleProvider": "OpenAICompatible",
}


def _collect_provider_classes(providers_dir: Path) -> list[str]:
    """Return names of classes that inherit from LLMProviderInterface."""
    names: list[str] = []
    for py_file in sorted(providers_dir.glob("*.py")):
        try:
            tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
        except OSError, SyntaxError, UnicodeDecodeError:
            continue
        for node in ast.walk(tree):
            if not isinstance(node, ast.ClassDef):
                continue
            bases = node.bases
            for base in bases:
                base_name = None
                if isinstance(base, ast.Name):
                    base_name = base.id
                elif isinstance(base, ast.Attribute):
                    base_name = base.attr
                if base_name == PROVIDER_INTERFACE:
                    names.append(node.name)
    return names


def _collect_contract_test_classes(contract_file: Path) -> dict[str, set[str]]:
    """Return a mapping of test class name → test method names in the contract test file.

    Empty contract test classes would satisfy the class-existence check but
    leave the provider completely uncovered, so callers inspect the method names
    for mandatory contract facets.
    """
    try:
        tree = ast.parse(contract_file.read_text(encoding="utf-8"), filename=str(contract_file))
    except OSError, SyntaxError, UnicodeDecodeError:
        return {}
    result: dict[str, set[str]] = {}
    for node in ast.walk(tree):
        if not isinstance(node, ast.ClassDef):
            continue
        test_methods = {
            item.name
            for item in ast.walk(node)
            if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)) and item.name.startswith("test_")
        }
        result[node.name] = test_methods
    return result


def _has_stalled_read_coverage(method_names: set[str]) -> bool:
    return any("stall" in name for name in method_names)


def _has_cancellation_safe_close_coverage(method_names: set[str]) -> bool:
    return any(
        ("cancel" in name or "disconnect" in name) and ("close" in name or "ack" in name) for name in method_names
    )


def run_check(
    providers_dir: Path | None = None,
    contract_file: Path | None = None,
) -> list[str]:
    root = _repo_root()
    resolved_providers_dir = providers_dir if providers_dir is not None else root / PROVIDERS_DIR
    resolved_contract_file = contract_file if contract_file is not None else root / CONTRACT_TEST_FILE
    provider_classes = _collect_provider_classes(resolved_providers_dir)
    test_class_map = _collect_contract_test_classes(resolved_contract_file)

    violations: list[str] = []

    for provider_name in provider_classes:
        # Determine the name that should appear in test class names.
        handler_name = HANDLER_TESTED_PROVIDERS.get(provider_name, provider_name)

        if provider_name in HANDLER_TESTED_PROVIDERS:
            expected = f"Test{handler_name}StalledStreamContract (or similar)"
            note = f" (matched via keyword '{handler_name}')"
        else:
            expected = f"Test{provider_name}StalledStreamContract (or similar)"
            note = ""

        # Look for any test class whose name contains the handler/provider name
        # and "StalledStream" or "Contract".
        matching = [
            cls for cls in test_class_map if handler_name in cls and ("StalledStream" in cls or "Contract" in cls)
        ]

        if not matching:
            violations.append(
                f"Provider '{provider_name}'{note} has no stalled-stream contract test class "
                f"matching '{handler_name}' in {CONTRACT_TEST_FILE}. "
                f"Expected class name like: {expected}"
            )
            continue

        # 4-C: verify the contract test class is not empty (has at least one test_ method).
        empty_classes = [cls for cls in matching if not test_class_map[cls]]
        for cls in empty_classes:
            violations.append(
                f"Contract test class '{cls}' for provider '{provider_name}'{note} "
                f"has no 'test_' methods. Add at least one stalled-stream test method."
            )
        for cls in matching:
            method_names = test_class_map[cls]
            if not method_names:
                continue
            if not _has_stalled_read_coverage(method_names):
                violations.append(
                    f"Contract test class '{cls}' for provider '{provider_name}'{note} "
                    "must include a stalled read test method with 'stall' in its name."
                )
            if not _has_cancellation_safe_close_coverage(method_names):
                violations.append(
                    f"Contract test class '{cls}' for provider '{provider_name}'{note} "
                    "must include a cancellation-safe close test method with cancel/disconnect "
                    "and close/ack in its name."
                )

    return violations


def main() -> int:
    root = _repo_root()
    providers_dir = root / PROVIDERS_DIR
    contract_file = root / CONTRACT_TEST_FILE

    if not providers_dir.is_dir():
        print(f"ERROR: providers directory not found: {providers_dir}", file=sys.stderr)
        return 2

    if not contract_file.is_file():
        print(f"ERROR: contract test file not found: {contract_file}", file=sys.stderr)
        return 2

    violations = run_check(providers_dir, contract_file)

    if not violations:
        print("Provider contract test check passed.")
        return 0

    for v in violations:
        print(f"CONTRACT TEST VIOLATION: {v}")
    print(f"\nFix the above violations in {CONTRACT_TEST_FILE} or update HANDLER_TESTED_PROVIDERS in this script.")
    return 1


if __name__ == "__main__":
    sys.exit(main())
