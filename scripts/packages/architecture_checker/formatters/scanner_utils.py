"""Scanner utilities for architecture checker."""

import ast
from pathlib import Path
from typing import Any, cast

from scripts.packages.architecture_checker.models.violations import TransactionPatternViolation


def categorize_file(py_file: Path) -> str:
    """Categorize a file into transaction pattern layers."""
    file_str = str(py_file)

    if "unit_of_work.py" in file_str:
        return "UnitOfWork"

    if "migration.py" in file_str or "settings.py" in file_str:
        return "Migration/Config"

    if "/repositories/" in file_str:
        return "Repositories"

    if "/usecase/" in file_str:
        return "UseCase"

    if "/presentation/" in file_str:
        return "Presentation"

    if "/domain/" in file_str:
        return "Domain"

    return "Other"


def scan_layer_for_transactions(
    layer_config: Any,
    commit_counts: dict[str, int],
    rollback_counts: dict[str, int],
    flush_counts: dict[str, int],
    transaction_violations: list[TransactionPatternViolation],
) -> None:
    """Scan infrastructure layer for transaction patterns."""
    if not layer_config or not layer_config.path.exists():
        return

    for py_file in _iter_python_files(layer_config.path):
        category = categorize_file(py_file)
        _scan_file_for_transactions(
            py_file,
            category,
            commit_counts,
            rollback_counts,
            flush_counts,
            transaction_violations,
            record_violations=category == "Repositories",
        )


def scan_files_for_transactions(
    path: Path,
    category: str,
    commit_counts: dict[str, int],
    rollback_counts: dict[str, int],
    flush_counts: dict[str, int],
    transaction_violations: list[TransactionPatternViolation],
    record_violations: bool,
) -> None:
    """Scan files in a layer for transaction patterns."""
    for py_file in _iter_python_files(path):
        _scan_file_for_transactions(
            py_file,
            category,
            commit_counts,
            rollback_counts,
            flush_counts,
            transaction_violations,
            record_violations=record_violations,
        )


def record_transaction_violation(
    py_file: Path,
    node: ast.Call,
    method: str,
    content: str,
    transaction_violations: list[TransactionPatternViolation],
) -> None:
    """Record a transaction pattern violation."""
    code = content.split("\n")[node.lineno - 1].strip() if node.lineno <= len(content.split("\n")) else ""
    violation = TransactionPatternViolation(file_path=py_file, line_num=node.lineno, method=method, code=code)
    transaction_violations.append(violation)


def _scan_file_for_transactions(
    py_file: Path,
    category: str,
    commit_counts: dict[str, int],
    rollback_counts: dict[str, int],
    flush_counts: dict[str, int],
    transaction_violations: list[TransactionPatternViolation],
    record_violations: bool,
) -> None:
    parse_result = _parse_python_file(py_file)
    if not parse_result:
        return
    content, tree = parse_result
    for call_node in _iter_method_calls(tree):
        _process_transaction_call(
            call_node,
            category,
            py_file,
            content,
            commit_counts,
            rollback_counts,
            flush_counts,
            transaction_violations,
            record_violations,
        )


def _process_transaction_call(
    call_node: ast.Call,
    category: str,
    py_file: Path,
    content: str,
    commit_counts: dict[str, int],
    rollback_counts: dict[str, int],
    flush_counts: dict[str, int],
    transaction_violations: list[TransactionPatternViolation],
    record_violations: bool,
) -> None:
    method = _get_transaction_method(call_node)
    if not method:
        return
    func = call_node.func
    if not isinstance(func, ast.Attribute):
        return
    func_value = cast(ast.AST, func.value)
    if method == "flush" and _is_system_flush(func_value):
        return
    _increment_counts(method, category, commit_counts, rollback_counts, flush_counts)
    if record_violations and not (category == "Repositories" and method == "flush"):
        record_transaction_violation(py_file, call_node, method, content, transaction_violations)


def _parse_python_file(py_file: Path) -> tuple[str, ast.AST] | None:
    try:
        with open(py_file, encoding="utf-8") as file_handle:
            content = file_handle.read()
        return content, ast.parse(content, filename=str(py_file))
    except Exception:
        return None


def _iter_python_files(path: Path) -> list[Path]:
    return [py_file for py_file in path.rglob("*.py") if py_file.name != "__init__.py"]


def _iter_method_calls(tree: ast.AST) -> list[ast.Call]:
    return [node for node in ast.walk(tree) if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)]


def _get_transaction_method(call_node: ast.Call) -> str | None:
    if not isinstance(call_node.func, ast.Attribute):
        return None
    if call_node.func.attr in ("commit", "rollback", "flush"):
        return call_node.func.attr
    return None


def _is_system_flush(node: ast.AST) -> bool:
    chain: list[str] = []
    current = node
    while isinstance(current, ast.Attribute):
        chain.append(current.attr)
        current = current.value
    if isinstance(current, ast.Name):
        chain.append(current.id)
    chain.reverse()
    chain_str = ".".join(chain)
    return chain_str in ("sys.stdout", "sys.stderr")


def _increment_counts(
    method: str,
    category: str,
    commit_counts: dict[str, int],
    rollback_counts: dict[str, int],
    flush_counts: dict[str, int],
) -> None:
    if method == "commit":
        commit_counts[category] += 1
    elif method == "rollback":
        rollback_counts[category] += 1
    elif method == "flush":
        flush_counts[category] += 1
