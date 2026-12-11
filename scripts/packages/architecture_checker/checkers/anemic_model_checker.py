"""Anemic domain model checker."""

import ast
import logging
from pathlib import Path

from pydantic import BaseModel, ConfigDict

from scripts.packages.architecture_checker.models.statistics import DomainModelStatistics
from scripts.packages.architecture_checker.models.violations import AnemicDomainModelViolation


class EntityData(BaseModel):
    """Structure for entity data."""

    model_config = ConfigDict(frozen=True)

    class_name: str
    property_count: int
    business_method_count: int


class AnemicDomainModelChecker:
    """Checker for anemic domain model anti-pattern.

    Entities should have business logic methods, not just properties and data.
    """

    def __init__(self, project_root: Path, anemic_threshold: int = 1):
        """Initialize the anemic domain model checker.

        Args:
            project_root: Root directory of the project
            anemic_threshold: Maximum number of business methods before considering anemic
        """
        self.project_root = project_root
        self.anemic_threshold = anemic_threshold
        self.violations: list[AnemicDomainModelViolation] = []
        self.statistics = DomainModelStatistics()
        self.logger = logging.getLogger(__name__)

    def check_file(self, file_path: Path, tree: ast.AST) -> None:
        """Check for anemic domain model anti-pattern.

        Args:
            file_path: Path to the file being checked
            tree: AST tree of the file
        """

        visitor = DomainModelVisitor(self.anemic_threshold)
        visitor.visit(tree)

        # Record violations
        for entity_data in visitor.entities:
            self.statistics.total_entities += 1
            self.statistics.anemic_entities += 1

            violation = AnemicDomainModelViolation(
                file_path=file_path,
                class_name=entity_data.class_name,
                property_count=entity_data.property_count,
                business_method_count=entity_data.business_method_count,
                reason=f"Entity has {entity_data.property_count} field(s)/property(ies) but only "
                f"{entity_data.business_method_count} business method(s). "
                f"Consider moving business logic from UseCase layer to this entity.",
            )
            self.violations.append(violation)

            self.logger.warning(
                f"Anemic domain model in {file_path.relative_to(self.project_root)}: "
                f"{entity_data.class_name} - {violation.reason}"
            )

    def get_violations(self) -> list[AnemicDomainModelViolation]:
        """Get all anemic domain model violations found.

        Returns:
            List of anemic domain model violations
        """
        return self.violations

    def get_statistics(self) -> DomainModelStatistics:
        """Get domain model health statistics.

        Returns:
            Domain model statistics
        """
        return self.statistics


class DomainModelVisitor(ast.NodeVisitor):
    """Collect anemic domain model violations."""

    def __init__(self, anemic_threshold: int):
        self.anemic_threshold = anemic_threshold
        self.entities: list[EntityData] = []

    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        if self._should_exclude_class(node):
            self.generic_visit(node)
            return

        field_count, property_count, business_method_count = self._count_members(node)
        total_data_members = field_count + property_count
        if total_data_members > 0 and business_method_count <= self.anemic_threshold:
            self.entities.append(
                EntityData(
                    class_name=node.name,
                    property_count=total_data_members,
                    business_method_count=business_method_count,
                )
            )

        self.generic_visit(node)

    def _count_members(self, node: ast.ClassDef) -> tuple[int, int, int]:
        field_count = 0
        property_count = 0
        business_method_count = 0

        for item in node.body:
            if isinstance(item, ast.AnnAssign) and isinstance(item.target, ast.Name):
                field_count += 1
            elif isinstance(item, ast.Assign):
                field_count += len(item.targets)
            elif isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                if self._is_property(item):
                    property_count += 1
                elif self._is_business_method(item):
                    business_method_count += 1
        return field_count, property_count, business_method_count

    @staticmethod
    def _is_property(node: ast.FunctionDef | ast.AsyncFunctionDef) -> bool:
        return any(
            (isinstance(dec, ast.Name) and dec.id == "property")
            or (isinstance(dec, ast.Attribute) and dec.attr == "property")
            for dec in node.decorator_list
        )

    def _is_business_method(self, node: ast.FunctionDef | ast.AsyncFunctionDef) -> bool:
        if node.name.startswith("_") and not (node.name.startswith("__") and node.name.endswith("__")):
            return False
        if node.name.startswith("__") and node.name.endswith("__"):
            return False
        return not self._is_validator(node)

    @staticmethod
    def _is_validator(node: ast.FunctionDef | ast.AsyncFunctionDef) -> bool:
        validator_names = {"field_validator", "model_validator"}
        return any(DomainModelVisitor._decorator_name(dec) in validator_names for dec in node.decorator_list)

    def _should_exclude_class(self, node: ast.ClassDef) -> bool:
        base_names = [self._extract_base_name(base) for base in node.bases]
        if any(name in ("ABC", "Exception", "Protocol") for name in base_names):
            return True
        return any(self._is_dataclass_decorator(dec) for dec in node.decorator_list)

    @staticmethod
    def _extract_base_name(base: ast.expr) -> str | None:
        if isinstance(base, ast.Name):
            return base.id
        if isinstance(base, ast.Attribute):
            return base.attr
        return None

    @staticmethod
    def _is_dataclass_decorator(dec: ast.AST) -> bool:
        if isinstance(dec, ast.Name):
            return dec.id == "dataclass"
        if isinstance(dec, ast.Attribute):
            return dec.attr == "dataclass"
        return False

    @staticmethod
    def _decorator_name(dec: ast.AST) -> str | None:
        target = dec
        if isinstance(target, ast.Call):
            target = target.func
        if isinstance(target, ast.Name):
            return target.id
        if isinstance(target, ast.Attribute):
            return target.attr
        return None
