"""Tests for anemic domain model checker."""

import ast
from pathlib import Path

import pytest

from scripts.packages.architecture_checker.checkers.anemic_model_checker import (
    AnemicDomainModelChecker,
)


@pytest.fixture
def project_root(tmp_path: Path) -> Path:
    """Create a temporary project root directory."""
    return tmp_path


class TestAnemicDomainModelChecker:
    """Tests for AnemicDomainModelChecker."""

    def test_healthy_entity_with_business_logic(self, project_root: Path) -> None:
        """Test that entities with business logic are not flagged as anemic."""
        code = """
class User:
    name: str
    email: str

    def validate_email(self) -> bool:
        return "@" in self.email

    def update_name(self, new_name: str) -> None:
        self.name = new_name
"""
        tree = ast.parse(code)
        checker = AnemicDomainModelChecker(project_root, anemic_threshold=0)
        checker.check_file(project_root / "test.py", tree)

        assert len(checker.get_violations()) == 0
        assert checker.get_statistics().total_entities == 0
        assert checker.get_statistics().anemic_entities == 0

    def test_anemic_entity_with_only_properties(self, project_root: Path) -> None:
        """Test that entities with only properties are flagged as anemic."""
        code = """
class User:
    name: str
    email: str
"""
        tree = ast.parse(code)
        checker = AnemicDomainModelChecker(project_root, anemic_threshold=0)
        checker.check_file(project_root / "test.py", tree)

        violations = checker.get_violations()
        assert len(violations) == 1
        assert violations[0].class_name == "User"
        assert violations[0].property_count == 2
        assert violations[0].business_method_count == 0
        assert checker.get_statistics().total_entities == 1
        assert checker.get_statistics().anemic_entities == 1

    def test_anemic_entity_with_only_property_decorator(self, project_root: Path) -> None:
        """Test that entities with only @property are flagged as anemic."""
        code = """
class User:
    _name: str

    @property
    def name(self) -> str:
        return self._name
"""
        tree = ast.parse(code)
        checker = AnemicDomainModelChecker(project_root, anemic_threshold=0)
        checker.check_file(project_root / "test.py", tree)

        violations = checker.get_violations()
        assert len(violations) == 1
        assert violations[0].class_name == "User"
        assert violations[0].property_count == 2  # _name field + name property
        assert violations[0].business_method_count == 0

    def test_exclude_abc_classes(self, project_root: Path) -> None:
        """Test that ABC classes are excluded from checks."""
        code = """
from abc import ABC

class UserRepository(ABC):
    def save(self, user):
        pass
"""
        tree = ast.parse(code)
        checker = AnemicDomainModelChecker(project_root, anemic_threshold=0)
        checker.check_file(project_root / "test.py", tree)

        assert len(checker.get_violations()) == 0

    def test_exclude_exception_classes(self, project_root: Path) -> None:
        """Test that Exception classes are excluded from checks."""
        code = """
class UserNotFoundError(Exception):
    message: str
"""
        tree = ast.parse(code)
        checker = AnemicDomainModelChecker(project_root, anemic_threshold=0)
        checker.check_file(project_root / "test.py", tree)

        assert len(checker.get_violations()) == 0

    def test_exclude_protocol_classes(self, project_root: Path) -> None:
        """Test that Protocol classes are excluded from checks."""
        code = """
from typing import Protocol

class Hashable(Protocol):
    def hash(self) -> int:
        ...
"""
        tree = ast.parse(code)
        checker = AnemicDomainModelChecker(project_root, anemic_threshold=0)
        checker.check_file(project_root / "test.py", tree)

        assert len(checker.get_violations()) == 0

    def test_exclude_dataclass(self, project_root: Path) -> None:
        """Test that dataclass are excluded from checks."""
        code = """
from dataclasses import dataclass

@dataclass
class UserDTO:
    name: str
    email: str
"""
        tree = ast.parse(code)
        checker = AnemicDomainModelChecker(project_root, anemic_threshold=0)
        checker.check_file(project_root / "test.py", tree)

        assert len(checker.get_violations()) == 0

    def test_pydantic_validators_not_counted_as_business_methods(self, project_root: Path) -> None:
        """Test that Pydantic validators are not counted as business methods."""
        code = """
from pydantic import field_validator

class User:
    name: str
    email: str

    @field_validator("email")
    def validate_email(cls, value):
        if "@" not in value:
            raise ValueError("Invalid email")
        return value
"""
        tree = ast.parse(code)
        checker = AnemicDomainModelChecker(project_root, anemic_threshold=0)
        checker.check_file(project_root / "test.py", tree)

        violations = checker.get_violations()
        assert len(violations) == 1
        assert violations[0].class_name == "User"
        assert violations[0].business_method_count == 0

    def test_private_methods_not_counted_as_business_methods(self, project_root: Path) -> None:
        """Test that private methods are not counted as business methods."""
        code = """
class User:
    name: str

    def _internal_helper(self):
        pass
"""
        tree = ast.parse(code)
        checker = AnemicDomainModelChecker(project_root, anemic_threshold=0)
        checker.check_file(project_root / "test.py", tree)

        violations = checker.get_violations()
        assert len(violations) == 1
        assert violations[0].business_method_count == 0

    def test_magic_methods_not_counted_as_business_methods(self, project_root: Path) -> None:
        """Test that magic methods are not counted as business methods."""
        code = """
class User:
    name: str

    def __str__(self):
        return self.name
"""
        tree = ast.parse(code)
        checker = AnemicDomainModelChecker(project_root, anemic_threshold=0)
        checker.check_file(project_root / "test.py", tree)

        violations = checker.get_violations()
        assert len(violations) == 1
        assert violations[0].business_method_count == 0

    def test_threshold_parameter(self, project_root: Path) -> None:
        """Test that threshold parameter works correctly."""
        code = """
class User:
    name: str
    email: str

    def validate(self):
        pass
"""
        # With threshold=0, entity needs at least 1 business method (violation)
        checker_threshold_0 = AnemicDomainModelChecker(project_root, anemic_threshold=0)
        checker_threshold_0.check_file(project_root / "test.py", ast.parse(code))
        assert len(checker_threshold_0.get_violations()) == 0  # Has 1 method

        # With threshold=1, entity needs at least 2 business methods (violation)
        checker_threshold_1 = AnemicDomainModelChecker(project_root, anemic_threshold=1)
        checker_threshold_1.check_file(project_root / "test.py", ast.parse(code))
        assert len(checker_threshold_1.get_violations()) == 1  # Has only 1 method

    def test_multiple_entities_in_single_file(self, project_root: Path) -> None:
        """Test handling multiple entities in a single file."""
        code = """
class HealthyEntity:
    name: str

    def do_something(self):
        pass

class AnemicEntity:
    value: str
"""
        tree = ast.parse(code)
        checker = AnemicDomainModelChecker(project_root, anemic_threshold=0)
        checker.check_file(project_root / "test.py", tree)

        violations = checker.get_violations()
        assert len(violations) == 1
        assert violations[0].class_name == "AnemicEntity"
        assert checker.get_statistics().total_entities == 1
        assert checker.get_statistics().anemic_entities == 1

    def test_empty_class_not_flagged(self, project_root: Path) -> None:
        """Test that empty classes (no data members) are not flagged."""
        code = """
class EmptyClass:
    def some_method(self):
        pass
"""
        tree = ast.parse(code)
        checker = AnemicDomainModelChecker(project_root, anemic_threshold=0)
        checker.check_file(project_root / "test.py", tree)

        assert len(checker.get_violations()) == 0

    def test_violation_message_format(self, project_root: Path) -> None:
        """Test that violation messages are properly formatted."""
        code = """
class User:
    name: str
    email: str
"""
        tree = ast.parse(code)
        checker = AnemicDomainModelChecker(project_root, anemic_threshold=0)
        checker.check_file(project_root / "test.py", tree)

        violations = checker.get_violations()
        assert len(violations) == 1
        violation = violations[0]
        assert "2 field(s)/property(ies)" in violation.reason
        assert "0 business method(s)" in violation.reason
        assert "Consider moving business logic from UseCase layer" in violation.reason
