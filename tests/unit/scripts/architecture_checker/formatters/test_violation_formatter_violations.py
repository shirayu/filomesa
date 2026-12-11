"""Tests for violation formatter violation-specific formatting."""

from pathlib import Path
from unittest.mock import MagicMock

import pytest

from scripts.packages.architecture_checker.formatters.violation_formatter import ViolationFormatter
from scripts.packages.architecture_checker.models.config import ArchitectureConfig, RaiseCheckerConfig
from scripts.packages.architecture_checker.models.enums import LayerType
from scripts.packages.architecture_checker.models.statistics import DependencyCount, LayerStatistics
from scripts.packages.architecture_checker.models.violations import (
    AggregateViolation,
    AnemicDomainModelViolation,
    RaiseExceptionViolation,
    TransactionPatternViolation,
)


class TestViolationFormatterViolations:
    """Tests for ViolationFormatter violation-specific formatting."""

    @pytest.fixture
    def project_root(self, tmp_path: Path) -> Path:
        """Create temporary project root."""
        return tmp_path

    @pytest.fixture
    def config(self, project_root: Path) -> ArchitectureConfig:
        """Create test architecture configuration."""
        backend_root = project_root / "backend"
        backend_root.mkdir(parents=True, exist_ok=True)

        config = ArchitectureConfig.create_clean_architecture(backend_root=backend_root, package_name="test_app")

        # Create layer directories
        for layer_config in config.layers.values():
            layer_config.path.mkdir(parents=True, exist_ok=True)

        return config

    @pytest.fixture
    def layer_stats(self) -> dict[LayerType, LayerStatistics]:
        """Create test layer statistics."""
        return {
            LayerType.DOMAIN: LayerStatistics(
                files=5,
                lines_of_code=200,
                violations=0,
                dependencies=DependencyCount(
                    domain=10,
                    usecase=0,
                    infrastructure=0,
                    presentation=0,
                    external=5,
                    standard_library=15,
                ),
            ),
            LayerType.USECASE: LayerStatistics(
                files=8,
                lines_of_code=350,
                violations=1,
                dependencies=DependencyCount(
                    domain=20,
                    usecase=5,
                    infrastructure=1,
                    presentation=0,
                    external=10,
                    standard_library=20,
                ),
            ),
            LayerType.INFRASTRUCTURE: LayerStatistics(
                files=12,
                lines_of_code=500,
                violations=0,
                dependencies=DependencyCount(
                    domain=30,
                    usecase=0,
                    infrastructure=15,
                    presentation=0,
                    external=25,
                    standard_library=30,
                ),
            ),
            LayerType.PRESENTATION: LayerStatistics(
                files=10,
                lines_of_code=400,
                violations=0,
                dependencies=DependencyCount(
                    domain=15,
                    usecase=20,
                    infrastructure=10,
                    presentation=5,
                    external=15,
                    standard_library=25,
                ),
            ),
        }

    def test_format_all_with_transaction_violations(
        self,
        project_root: Path,
        config: ArchitectureConfig,
        layer_stats: dict[LayerType, LayerStatistics],
    ):
        """Test formatting with transaction pattern violations."""
        violation_file = config.layers[LayerType.INFRASTRUCTURE].path / "repository.py"
        violation_file.write_text("# test file")

        transaction_violations = [
            TransactionPatternViolation(
                file_path=violation_file, line_num=10, method="commit", code="self.session.commit()"
            )
        ]

        formatter = ViolationFormatter(
            project_root=project_root,
            config=config,
            test_config=None,
            layer_stats=layer_stats,
            test_layer_stats={},
            violations=[],
            test_violations=[],
            transaction_violations=transaction_violations,
            uow_usage_violations=[],
            anemic_violations=[],
            anemic_threshold=2,
        )

        result = formatter.format_all()
        assert "Transaction Pattern Violations" in result
        assert "repository.py" in result
        assert "commit" in result

    def test_format_all_with_raise_violations(
        self,
        project_root: Path,
        config: ArchitectureConfig,
        layer_stats: dict[LayerType, LayerStatistics],
    ) -> None:
        """Render raise exception violations when present."""

        violation_file = config.layers[LayerType.DOMAIN].path / "entities.py"
        violation_file.write_text("# test")
        raise_violation = RaiseExceptionViolation(
            file_path=violation_file,
            line_num=5,
            exception_type="ValueError",
            expected="AppException",
            code="raise ValueError('boom')",
            reason="legacy",
        )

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
            raise_violations=[raise_violation],
            raise_checker_config=RaiseCheckerConfig(enforce_app_exception=True, rules=[]),
        )

        result = formatter.format_all()
        assert "Raise Exception Violations" in result
        assert "entities.py" in result
        assert "ValueError" in result

    def test_format_all_with_anemic_violations(
        self,
        project_root: Path,
        config: ArchitectureConfig,
        layer_stats: dict[LayerType, LayerStatistics],
    ):
        """Test formatting with anemic domain model violations."""
        violation_file = config.layers[LayerType.DOMAIN].path / "user.py"
        violation_file.write_text("# test file")

        anemic_violations = [
            AnemicDomainModelViolation(
                file_path=violation_file,
                class_name="User",
                property_count=5,
                business_method_count=0,
                reason="Has 5 properties/fields but only 0 business methods",
            )
        ]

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
            anemic_violations=anemic_violations,
            anemic_threshold=2,
        )

        result = formatter.format_all()
        assert "Anemic Domain Model Violations" in result
        assert "user.py" in result
        assert "User" in result

    def test_format_all_with_aggregate_violations(
        self,
        project_root: Path,
        config: ArchitectureConfig,
        layer_stats: dict[LayerType, LayerStatistics],
    ):
        """Test formatting with aggregate consistency violations."""
        violation_file = config.layers[LayerType.INFRASTRUCTURE].path / "repository.py"
        violation_file.write_text("# test file")

        aggregate_violations = [
            AggregateViolation(
                file_path=violation_file,
                line_num=20,
                method_name="save_message",
                entity_name="ChatMessage",
                aggregate_root="ChatSession",
                violation_type="direct_save",
                reason="Child entity should be saved through aggregate root",
            )
        ]

        mock_checker = MagicMock()
        mock_checker.aggregate_config.aggregates = {"ChatSession": ["ChatMessage"]}
        mock_checker.get_checked_file_count.return_value = 10
        mock_checker.get_violations_by_aggregate.return_value = {"ChatSession": aggregate_violations}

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
            aggregate_violations=aggregate_violations,
            aggregate_checker=mock_checker,
        )

        result = formatter.format_all()
        assert "DDD AGGREGATE CONSISTENCY VIOLATIONS" in result
        assert "save_message" in result
        assert "ChatMessage" in result
        assert "ChatSession" in result
