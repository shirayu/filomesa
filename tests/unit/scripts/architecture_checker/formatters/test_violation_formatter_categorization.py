"""Tests for violation formatter file categorization and scanning."""

import ast
from pathlib import Path

from scripts.packages.architecture_checker.formatters.scanner_utils import (
    categorize_file,
    record_transaction_violation,
)
from scripts.packages.architecture_checker.models.violations import TransactionPatternViolation


class TestViolationFormatterCategorization:
    """Tests for ViolationFormatter file categorization and scanning."""

    def test_categorize_file_unit_of_work(self, tmp_path: Path) -> None:
        """Test file categorization for unit_of_work.py."""
        file_path = tmp_path / "unit_of_work.py"
        category = categorize_file(file_path)
        assert category == "UnitOfWork"

    def test_categorize_file_migration(self, tmp_path: Path) -> None:
        """Test file categorization for migration.py."""
        file_path = tmp_path / "migration.py"
        category = categorize_file(file_path)
        assert category == "Migration/Config"

    def test_categorize_file_settings(self, tmp_path: Path) -> None:
        """Test file categorization for settings.py."""
        file_path = tmp_path / "settings.py"
        category = categorize_file(file_path)
        assert category == "Migration/Config"

    def test_categorize_file_repositories(self, tmp_path: Path) -> None:
        """Test file categorization for repository files."""
        file_path = tmp_path / "infrastructure" / "repositories" / "user_repository.py"
        category = categorize_file(file_path)
        assert category == "Repositories"

    def test_categorize_file_usecase(self, tmp_path: Path) -> None:
        """Test file categorization for usecase files."""
        file_path = tmp_path / "usecase" / "user_usecase.py"
        category = categorize_file(file_path)
        assert category == "UseCase"

    def test_categorize_file_presentation(self, tmp_path: Path) -> None:
        """Test file categorization for presentation files."""
        file_path = tmp_path / "presentation" / "api.py"
        category = categorize_file(file_path)
        assert category == "Presentation"

    def test_categorize_file_domain(self, tmp_path: Path) -> None:
        """Test file categorization for domain files."""
        file_path = tmp_path / "domain" / "models.py"
        category = categorize_file(file_path)
        assert category == "Domain"

    def test_categorize_file_other(self, tmp_path: Path) -> None:
        """Test file categorization for other files."""
        file_path = tmp_path / "utils" / "helper.py"
        category = categorize_file(file_path)
        assert category == "Other"

    def test_record_transaction_violation(self, tmp_path: Path):
        """Test recording a transaction violation."""
        test_file = tmp_path / "test.py"
        content = "self.session.commit()"
        test_file.write_text(content)

        tree = ast.parse(content)
        node = next(n for n in ast.walk(tree) if isinstance(n, ast.Call))

        violations: list[TransactionPatternViolation] = []
        record_transaction_violation(test_file, node, "commit", content, violations)

        assert len(violations) == 1
        assert violations[0].method == "commit"
        assert violations[0].file_path == test_file
