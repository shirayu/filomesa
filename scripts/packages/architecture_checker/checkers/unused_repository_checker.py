"""Checker for repository interfaces with invalid UnitOfWork/exempt classification."""

import ast
import logging
from pathlib import Path

from scripts.packages.architecture_checker.models.violations import (
    RepositoryInterfaceRegistrationIssue,
    UnusedRepositoryInterfaceViolation,
)

EXEMPT_MARKER = "# lint: uow-exempt"


class UnusedRepositoryChecker:
    """Detect repository Protocol interfaces with invalid UoW registration state.

    Every domain repository interface must be exactly one of:
    - A property on UnitOfWorkInterface (the normal path), or
    - Annotated with '# lint: uow-exempt' on the line before the class definition
      (for interfaces injected directly, e.g. file-system-backed or read-only query repos).
    """

    def __init__(self, project_root: Path, domain_path: Path):
        self.project_root = project_root
        self.domain_path = domain_path
        self.violations: list[UnusedRepositoryInterfaceViolation] = []
        self.logger = logging.getLogger(__name__)

    def check(self) -> None:
        """Scan all repository interface files and report invalid registration state."""
        repositories_path = self.domain_path / "repositories"
        if not repositories_path.exists():
            return

        uow_interfaces = self._collect_uow_interfaces(repositories_path / "unit_of_work.py")

        for file_path in sorted(repositories_path.glob("*.py")):
            if file_path.name in ("__init__.py", "unit_of_work.py"):
                continue
            self._check_file(file_path, uow_interfaces)

    def _check_file(self, file_path: Path, uow_interfaces: set[str]) -> None:
        try:
            source = file_path.read_text(encoding="utf-8")
            tree = ast.parse(source, filename=str(file_path))
        except Exception as exc:
            self.logger.warning(f"Failed to parse {file_path}: {exc}")
            return

        lines = source.splitlines()
        for node in ast.walk(tree):
            if not isinstance(node, ast.ClassDef):
                continue
            if not self._is_protocol_class(node):
                continue
            is_uow_registered = node.name in uow_interfaces
            is_exempt = self._has_exempt_marker(node, lines)
            if is_uow_registered and is_exempt:
                self._report_dual_registration(file_path, node.name)
                continue
            if not is_uow_registered and not is_exempt:
                self._report_unregistered(file_path, node.name)

    def _report_unregistered(self, file_path: Path, interface_name: str) -> None:
        violation = UnusedRepositoryInterfaceViolation(
            file_path=file_path,
            interface_name=interface_name,
            reason=(
                f"'{interface_name}' is not registered as a UnitOfWorkInterface property "
                f"and has no '# lint: uow-exempt' marker. "
                f"Either add it to UnitOfWorkInterface or mark it with '{EXEMPT_MARKER}'."
            ),
        )
        self._add_violation(violation)

    def _report_dual_registration(self, file_path: Path, interface_name: str) -> None:
        violation = UnusedRepositoryInterfaceViolation(
            file_path=file_path,
            interface_name=interface_name,
            issue=RepositoryInterfaceRegistrationIssue.DUAL_REGISTERED_AND_EXEMPT,
            reason=(
                f"'{interface_name}' is both registered as a UnitOfWorkInterface property "
                f"and marked with '{EXEMPT_MARKER}'. Repository Protocols must be exactly one of "
                "UnitOfWork-registered or direct-DI exempt."
            ),
        )
        self._add_violation(violation)

    def _add_violation(self, violation: UnusedRepositoryInterfaceViolation) -> None:
        self.violations.append(violation)
        self.logger.warning(
            "Invalid repository interface registration in "
            f"{violation.file_path.relative_to(self.project_root)}: {violation.interface_name}"
        )

    def get_violations(self) -> list[UnusedRepositoryInterfaceViolation]:
        return self.violations

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _is_protocol_class(node: ast.ClassDef) -> bool:
        return any(
            (isinstance(b, ast.Name) and b.id == "Protocol") or (isinstance(b, ast.Attribute) and b.attr == "Protocol")
            for b in node.bases
        )

    @staticmethod
    def _has_exempt_marker(node: ast.ClassDef, lines: list[str]) -> bool:
        """Return True if the exempt marker appears in the block of lines preceding the class.

        Walks upward from the class definition, skipping decorator lines and blank lines,
        until a non-decorator, non-blank line is found or the file start is reached.
        This handles cases where decorators sit between the marker and the `class` keyword.
        """
        # Collect decorator line numbers (1-based) so we can skip them
        decorator_linenos = {dec.lineno for dec in node.decorator_list}

        idx = node.lineno - 2  # convert to 0-based, start one line above class
        while idx >= 0:
            line = lines[idx]
            lineno_1based = idx + 1
            stripped = line.strip()
            if lineno_1based in decorator_linenos or stripped.startswith("@"):
                idx -= 1
                continue
            return EXEMPT_MARKER in line
        return False

    def _collect_uow_interfaces(self, uow_file: Path) -> set[str]:
        """Return all interface names declared as @property return types on UnitOfWorkInterface."""
        if not uow_file.exists():
            return set()
        try:
            source = uow_file.read_text(encoding="utf-8")
            tree = ast.parse(source, filename=str(uow_file))
        except Exception as exc:
            self.logger.warning(f"Failed to parse {uow_file}: {exc}")
            return set()

        for node in ast.walk(tree):
            if isinstance(node, ast.ClassDef) and node.name == "UnitOfWorkInterface":
                return self._extract_property_return_types(node)
        return set()

    @staticmethod
    def _extract_property_return_types(uow_class: ast.ClassDef) -> set[str]:
        names: set[str] = set()
        for item in uow_class.body:
            if not isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            if not any(isinstance(dec, ast.Name) and dec.id == "property" for dec in item.decorator_list):
                continue
            if not item.returns:
                continue
            name = _extract_name(item.returns)
            if name:
                names.add(name)
        return names


def _extract_name(annotation: ast.expr) -> str:
    if isinstance(annotation, ast.Name):
        return annotation.id
    if isinstance(annotation, ast.Attribute):
        return annotation.attr
    if isinstance(annotation, ast.Subscript):
        return _extract_name(annotation.value)
    return ""
