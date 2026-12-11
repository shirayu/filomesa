"""Tests for violation formatter statistics and test code formatting."""

from pathlib import Path

import pytest

from scripts.packages.architecture_checker.formatters.violation_formatter import ViolationFormatter
from scripts.packages.architecture_checker.models.config import ArchitectureConfig
from scripts.packages.architecture_checker.models.enums import LayerType
from scripts.packages.architecture_checker.models.statistics import DependencyCount, LayerStatistics
from scripts.packages.architecture_checker.models.violations import DependencyViolation


class TestViolationFormatterStatistics:
    """Tests for ViolationFormatter statistics formatting."""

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

    def test_format_test_statistics_with_test_config(
        self,
        project_root: Path,
        config: ArchitectureConfig,
        layer_stats: dict[LayerType, LayerStatistics],
    ):
        """Test formatting test statistics when test config is provided."""
        test_config = ArchitectureConfig.create_test_architecture(
            tests_root=project_root / "tests", package_name="test_app"
        )

        test_layer_stats = {
            LayerType.DOMAIN: LayerStatistics(
                files=3,
                lines_of_code=100,
                violations=0,
                dependencies=DependencyCount(
                    domain=5,
                    usecase=0,
                    infrastructure=0,
                    presentation=0,
                    external=2,
                    standard_library=10,
                ),
            ),
            LayerType.USECASE: LayerStatistics(
                files=2,
                lines_of_code=50,
                violations=0,
                dependencies=DependencyCount(
                    domain=3,
                    usecase=1,
                    infrastructure=0,
                    presentation=0,
                    external=1,
                    standard_library=5,
                ),
            ),
            LayerType.INFRASTRUCTURE: LayerStatistics(
                files=1,
                lines_of_code=30,
                violations=0,
                dependencies=DependencyCount(
                    domain=2,
                    usecase=0,
                    infrastructure=0,
                    presentation=0,
                    external=1,
                    standard_library=3,
                ),
            ),
            LayerType.PRESENTATION: LayerStatistics(
                files=1,
                lines_of_code=20,
                violations=0,
                dependencies=DependencyCount(
                    domain=1,
                    usecase=1,
                    infrastructure=1,
                    presentation=0,
                    external=1,
                    standard_library=2,
                ),
            ),
        }

        formatter = ViolationFormatter(
            project_root=project_root,
            config=config,
            test_config=test_config,
            layer_stats=layer_stats,
            test_layer_stats=test_layer_stats,
            violations=[],
            test_violations=[],
            transaction_violations=[],
            uow_usage_violations=[],
            anemic_violations=[],
            anemic_threshold=2,
        )

        result = formatter.format_all()
        assert "Test Code Layer Statistics" in result

    def test_format_aggregate_statistics_not_configured(
        self,
        project_root: Path,
        config: ArchitectureConfig,
        layer_stats: dict[LayerType, LayerStatistics],
    ):
        """Test aggregate statistics when checker is not configured."""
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
            aggregate_checker=None,
        )

        result = formatter.pattern_stats_formatter.format_aggregate_statistics()
        assert "Not configured - skipping aggregate checks" in result

    def test_format_domain_model_statistics_no_violations(self, formatter: ViolationFormatter) -> None:
        """Test domain model statistics when there are no violations."""
        result = formatter.transaction_stats_formatter.format_domain_model_statistics()
        # Rich's table wraps the assessment cell text across lines, so match the fragments.
        assert "No anemic models" in result
        assert "detected" in result
        assert "All entities" in result

    def test_format_test_code_violations(
        self,
        project_root: Path,
        config: ArchitectureConfig,
        layer_stats: dict[LayerType, LayerStatistics],
    ):
        """Test formatting test code violations."""
        test_file = project_root / "tests" / "test_something.py"
        test_file.parent.mkdir(parents=True, exist_ok=True)
        test_file.write_text("# test")

        test_violations = [
            DependencyViolation(
                file_path=test_file,
                line_num=5,
                import_statement="from something import forbidden",
                violation_type="forbidden",
            )
        ]

        formatter = ViolationFormatter(
            project_root=project_root,
            config=config,
            test_config=None,
            layer_stats=layer_stats,
            test_layer_stats={},
            violations=[],
            test_violations=test_violations,
            transaction_violations=[],
            uow_usage_violations=[],
            anemic_violations=[],
            anemic_threshold=2,
        )

        result = formatter.format_all()
        assert "Test Code Violations" in result
        assert "test_something.py" in result
