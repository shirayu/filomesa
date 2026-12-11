"""Tests for dependency checker."""

from pathlib import Path

import pytest

from scripts.packages.architecture_checker.checkers.dependency_checker import DependencyChecker
from scripts.packages.architecture_checker.models.config import ArchitectureConfig
from scripts.packages.architecture_checker.models.enums import LayerType


class TestDependencyChecker:
    """Tests for DependencyChecker."""

    @pytest.fixture
    def config(self, tmp_path: Path) -> ArchitectureConfig:
        """Create a test architecture configuration."""
        return ArchitectureConfig.create_clean_architecture(backend_root=tmp_path / "backend", package_name="test_app")

    def test_domain_to_domain_allowed(self, config: ArchitectureConfig) -> None:
        """Test that domain can depend on domain."""
        checker = DependencyChecker(config)
        assert not checker.is_violation(LayerType.DOMAIN, LayerType.DOMAIN)

    def test_domain_to_usecase_forbidden(self, config: ArchitectureConfig) -> None:
        """Test that domain cannot depend on usecase."""
        checker = DependencyChecker(config)
        assert checker.is_violation(LayerType.DOMAIN, LayerType.USECASE)

    def test_domain_to_infrastructure_forbidden(self, config: ArchitectureConfig) -> None:
        """Test that domain cannot depend on infrastructure."""
        checker = DependencyChecker(config)
        assert checker.is_violation(LayerType.DOMAIN, LayerType.INFRASTRUCTURE)

    def test_domain_to_presentation_forbidden(self, config: ArchitectureConfig) -> None:
        """Test that domain cannot depend on presentation."""
        checker = DependencyChecker(config)
        assert checker.is_violation(LayerType.DOMAIN, LayerType.PRESENTATION)

    def test_usecase_to_domain_allowed(self, config: ArchitectureConfig) -> None:
        """Test that usecase can depend on domain."""
        checker = DependencyChecker(config)
        assert not checker.is_violation(LayerType.USECASE, LayerType.DOMAIN)

    def test_usecase_to_usecase_allowed(self, config: ArchitectureConfig) -> None:
        """Test that usecase can depend on usecase."""
        checker = DependencyChecker(config)
        assert not checker.is_violation(LayerType.USECASE, LayerType.USECASE)

    def test_usecase_to_infrastructure_forbidden(self, config: ArchitectureConfig) -> None:
        """Test that usecase cannot depend on infrastructure."""
        checker = DependencyChecker(config)
        assert checker.is_violation(LayerType.USECASE, LayerType.INFRASTRUCTURE)

    def test_usecase_to_presentation_forbidden(self, config: ArchitectureConfig) -> None:
        """Test that usecase cannot depend on presentation."""
        checker = DependencyChecker(config)
        assert checker.is_violation(LayerType.USECASE, LayerType.PRESENTATION)

    def test_infrastructure_to_domain_allowed(self, config: ArchitectureConfig) -> None:
        """Test that infrastructure can depend on domain."""
        checker = DependencyChecker(config)
        assert not checker.is_violation(LayerType.INFRASTRUCTURE, LayerType.DOMAIN)

    def test_infrastructure_to_infrastructure_allowed(self, config: ArchitectureConfig) -> None:
        """Test that infrastructure can depend on infrastructure."""
        checker = DependencyChecker(config)
        assert not checker.is_violation(LayerType.INFRASTRUCTURE, LayerType.INFRASTRUCTURE)

    def test_infrastructure_to_usecase_forbidden(self, config: ArchitectureConfig) -> None:
        """Test that infrastructure cannot depend on usecase."""
        checker = DependencyChecker(config)
        assert checker.is_violation(LayerType.INFRASTRUCTURE, LayerType.USECASE)

    def test_infrastructure_to_presentation_forbidden(self, config: ArchitectureConfig) -> None:
        """Test that infrastructure cannot depend on presentation."""
        checker = DependencyChecker(config)
        assert checker.is_violation(LayerType.INFRASTRUCTURE, LayerType.PRESENTATION)

    def test_presentation_to_all_layers_allowed(self, config: ArchitectureConfig) -> None:
        """Test that presentation can depend on all other layers."""
        checker = DependencyChecker(config)
        assert not checker.is_violation(LayerType.PRESENTATION, LayerType.DOMAIN)
        assert not checker.is_violation(LayerType.PRESENTATION, LayerType.USECASE)
        assert not checker.is_violation(LayerType.PRESENTATION, LayerType.INFRASTRUCTURE)
        assert not checker.is_violation(LayerType.PRESENTATION, LayerType.PRESENTATION)

    def test_external_dependencies_always_allowed(self, config: ArchitectureConfig) -> None:
        """Test that external dependencies are always allowed."""
        checker = DependencyChecker(config)
        for layer in [LayerType.DOMAIN, LayerType.USECASE, LayerType.INFRASTRUCTURE, LayerType.PRESENTATION]:
            assert not checker.is_violation(layer, LayerType.EXTERNAL)

    def test_standard_library_always_allowed(self, config: ArchitectureConfig) -> None:
        """Test that standard library dependencies are always allowed."""
        checker = DependencyChecker(config)
        for layer in [LayerType.DOMAIN, LayerType.USECASE, LayerType.INFRASTRUCTURE, LayerType.PRESENTATION]:
            assert not checker.is_violation(layer, LayerType.STANDARD_LIBRARY)

    def test_unknown_layer_never_violation(self, config: ArchitectureConfig) -> None:
        """Test that unknown layers don't trigger violations."""
        checker = DependencyChecker(config)
        assert not checker.is_violation(LayerType.UNKNOWN, LayerType.DOMAIN)
        assert not checker.is_violation(LayerType.DOMAIN, LayerType.UNKNOWN)

    def test_check_import_creates_violation(self, config: ArchitectureConfig, tmp_path: Path) -> None:
        """Test that check_import records violations."""
        checker = DependencyChecker(config)
        file_path = tmp_path / "test/domain/entities/user.py"

        # Domain cannot import from usecase
        checker.check_import(
            file_path=file_path,
            line_num=5,
            import_name="test_app.usecase.some_service",
            from_layer=LayerType.DOMAIN,
            to_layer=LayerType.USECASE,
        )

        violations = checker.get_violations()
        assert len(violations) == 1
        assert violations[0].file_path == file_path
        assert violations[0].line_num == 5
        assert violations[0].import_statement == "test_app.usecase.some_service"
        assert violations[0].violation_type == "domain -> usecase"

    def test_check_import_no_violation_for_allowed(self, config: ArchitectureConfig, tmp_path: Path) -> None:
        """Test that check_import doesn't record allowed dependencies."""
        checker = DependencyChecker(config)
        file_path = tmp_path / "test/usecase/user_service.py"

        # Usecase can import from domain
        checker.check_import(
            file_path=file_path,
            line_num=3,
            import_name="test_app.domain.entities.user",
            from_layer=LayerType.USECASE,
            to_layer=LayerType.DOMAIN,
        )

        violations = checker.get_violations()
        assert len(violations) == 0

    def test_multiple_violations_accumulate(self, config: ArchitectureConfig, tmp_path: Path) -> None:
        """Test that multiple violations are accumulated."""
        checker = DependencyChecker(config)

        # First violation
        checker.check_import(
            file_path=tmp_path / "test/domain/entities/user.py",
            line_num=5,
            import_name="test_app.usecase.some_service",
            from_layer=LayerType.DOMAIN,
            to_layer=LayerType.USECASE,
        )

        # Second violation
        checker.check_import(
            file_path=tmp_path / "test/domain/entities/order.py",
            line_num=10,
            import_name="test_app.infrastructure.database",
            from_layer=LayerType.DOMAIN,
            to_layer=LayerType.INFRASTRUCTURE,
        )

        violations = checker.get_violations()
        assert len(violations) == 2
        assert violations[0].violation_type == "domain -> usecase"
        assert violations[1].violation_type == "domain -> infrastructure"
