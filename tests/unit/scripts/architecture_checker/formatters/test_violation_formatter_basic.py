"""Tests for violation formatter basic formatting."""

from pathlib import Path

import pytest

from scripts.packages.architecture_checker.formatters.violation_formatter import ViolationFormatter
from scripts.packages.architecture_checker.models.config import ArchitectureConfig, RaiseCheckerConfig
from scripts.packages.architecture_checker.models.enums import LayerType
from scripts.packages.architecture_checker.models.statistics import LayerStatistics
from scripts.packages.architecture_checker.models.violations import DependencyViolation


class TestViolationFormatterBasic:
    """Tests for basic ViolationFormatter operations."""

    @pytest.fixture
    def formatter(
        self,
        project_root: Path,
        config: ArchitectureConfig,
        layer_stats: dict[LayerType, LayerStatistics],
    ) -> ViolationFormatter:
        """Create test violation formatter."""
        return ViolationFormatter(
            project_root=project_root,
            config=config,
            test_config=None,
            layer_stats=layer_stats,
            test_layer_stats={},
            violations=[],
            test_violations=[],
            transaction_violations=[],
            uow_usage_violations=[],
            anemic_violations=[],
            anemic_threshold=2,
        )

    def test_format_all_no_violations(self, formatter: ViolationFormatter) -> None:
        """Test formatting when there are no violations."""
        result = formatter.format_all()
        assert "No Clean Architecture dependency violations found" in result
        assert "Main Code Layer Statistics" in result

    def test_format_all_with_dependency_violations(
        self,
        project_root: Path,
        config: ArchitectureConfig,
        layer_stats: dict[LayerType, LayerStatistics],
    ):
        """Test formatting with dependency violations."""
        violation_file = config.layers[LayerType.DOMAIN].path / "models.py"
        violation_file.write_text("# test file")

        violations = [
            DependencyViolation(
                file_path=violation_file,
                line_num=1,
                import_statement="from test_app.usecase import something",
                violation_type="usecase",
            )
        ]

        formatter = ViolationFormatter(
            project_root=project_root,
            config=config,
            test_config=None,
            layer_stats=layer_stats,
            test_layer_stats={},
            violations=violations,
            test_violations=[],
            transaction_violations=[],
            uow_usage_violations=[],
            anemic_violations=[],
            anemic_threshold=2,
        )

        result = formatter.format_all()
        assert "Clean Architecture dependency violations found" in result
        assert "Main Code Violations" in result
        assert "models.py" in result

    def test_format_all_includes_raise_statistics(
        self,
        project_root: Path,
        config: ArchitectureConfig,
        layer_stats: dict[LayerType, LayerStatistics],
    ) -> None:
        """Ensure exception handling statistics table is always rendered."""

        formatter = ViolationFormatter(
            project_root=project_root,
            config=config,
            test_config=None,
            layer_stats=layer_stats,
            test_layer_stats={},
            violations=[],
            test_violations=[],
            transaction_violations=[],
            uow_usage_violations=[],
            anemic_violations=[],
            anemic_threshold=2,
            raise_checker_config=RaiseCheckerConfig(enforce_app_exception=True, rules=[]),
        )

        result = formatter.format_all()
        assert "Exception Handling Statistics" in result
        assert "AppException enforcement" in result

    def test_format_summary_multiple_violation_types(
        self,
        project_root: Path,
        config: ArchitectureConfig,
        layer_stats: dict[LayerType, LayerStatistics],
    ):
        """Test summary formatting with multiple violation types."""
        from scripts.packages.architecture_checker.models.violations import TransactionPatternViolation

        violation_file1 = config.layers[LayerType.DOMAIN].path / "models.py"
        violation_file1.write_text("# test")
        violation_file2 = config.layers[LayerType.INFRASTRUCTURE].path / "repo.py"
        violation_file2.write_text("# test")

        violations = [
            DependencyViolation(
                file_path=violation_file1,
                line_num=1,
                import_statement="from test_app.usecase import something",
                violation_type="usecase",
            )
        ]

        transaction_violations = [
            TransactionPatternViolation(
                file_path=violation_file2, line_num=10, method="commit", code="self.session.commit()"
            )
        ]

        formatter = ViolationFormatter(
            project_root=project_root,
            config=config,
            test_config=None,
            layer_stats=layer_stats,
            test_layer_stats={},
            violations=violations,
            test_violations=[],
            transaction_violations=transaction_violations,
            uow_usage_violations=[],
            anemic_violations=[],
            anemic_threshold=2,
        )

        result = formatter.format_all()
        assert "Summary" in result
        assert "import violations" in result
        assert "transaction violations" in result

    def test_get_all_layers(self, formatter: ViolationFormatter) -> None:
        """Test getting all layer types."""
        layers = formatter.layer_stats_formatter.get_all_layers()
        assert LayerType.DOMAIN in layers
        assert LayerType.USECASE in layers
        assert LayerType.INFRASTRUCTURE in layers
        assert LayerType.PRESENTATION in layers
        assert LayerType.STANDARD_LIBRARY in layers
        assert LayerType.EXTERNAL in layers

    def test_get_ordered_layers(self, formatter: ViolationFormatter) -> None:
        """Test getting ordered layers for display."""
        layers = formatter.layer_stats_formatter.get_ordered_layers()
        # Presentation should be last
        assert layers[-1] == LayerType.PRESENTATION
        # Domain should be first
        assert layers[0] == LayerType.DOMAIN
