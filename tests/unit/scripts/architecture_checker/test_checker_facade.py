"""Tests for ArchitectureDependencyChecker facade."""

from __future__ import annotations

from pathlib import Path

from scripts.packages.architecture_checker.checker_facade import ArchitectureDependencyChecker
from scripts.packages.architecture_checker.models.config import (
    AggregateConfig,
    ArchitectureConfig,
    RaiseCheckerConfig,
)
from scripts.packages.architecture_checker.models.enums import LayerType


def _make_backend(tmp_path: Path, *, with_subdirs: bool = True) -> Path:
    """Create a minimal backend directory structure."""
    backend = tmp_path / "backend"
    backend.mkdir()
    for layer in ("domain", "usecase", "infrastructure", "presentation"):
        layer_dir = backend / layer
        layer_dir.mkdir()
    if with_subdirs:
        (backend / "domain" / "entities").mkdir()
        (backend / "domain" / "repositories").mkdir()
        (backend / "domain" / "errors").mkdir()
        (backend / "infrastructure" / "repositories").mkdir()
        (backend / "presentation" / "api").mkdir()
        (backend / "presentation" / "schemas").mkdir()
    return backend


class TestArchitectureDependencyCheckerInit:
    def test_init_with_config(self, tmp_path: Path) -> None:
        backend = _make_backend(tmp_path)
        config = ArchitectureConfig.create_clean_architecture(backend, "myapp")
        checker = ArchitectureDependencyChecker(config)

        assert checker.config is config
        assert checker.project_root == tmp_path
        assert checker.violations == []
        assert checker.transaction_violations == []
        assert checker.anemic_violations == []
        assert checker.aggregate_violations == []
        assert checker.uow_violations == []
        assert checker.isp_violations == []
        assert checker.raise_violations == []

    def test_init_with_aggregate_config(self, tmp_path: Path) -> None:
        backend = _make_backend(tmp_path)
        config = ArchitectureConfig.create_clean_architecture(backend, "myapp")
        agg_config = AggregateConfig(aggregates={"ChatSession": ["ChatMessage"]})
        checker = ArchitectureDependencyChecker(config, aggregate_config=agg_config)

        assert checker.aggregate_checker is not None

    def test_init_without_aggregate_config(self, tmp_path: Path) -> None:
        backend = _make_backend(tmp_path)
        config = ArchitectureConfig.create_clean_architecture(backend, "myapp")
        checker = ArchitectureDependencyChecker(config)

        assert checker.aggregate_checker is None

    def test_init_with_isp_enabled(self, tmp_path: Path) -> None:
        backend = _make_backend(tmp_path)
        config = ArchitectureConfig.create_clean_architecture(backend, "myapp")
        checker = ArchitectureDependencyChecker(config, check_isp=True)

        assert checker.isp_checker is not None

    def test_init_without_isp(self, tmp_path: Path) -> None:
        backend = _make_backend(tmp_path)
        config = ArchitectureConfig.create_clean_architecture(backend, "myapp")
        checker = ArchitectureDependencyChecker(config, check_isp=False)

        assert checker.isp_checker is None

    def test_init_with_raise_checker_config(self, tmp_path: Path) -> None:
        backend = _make_backend(tmp_path)
        config = ArchitectureConfig.create_clean_architecture(backend, "myapp")
        raise_config = RaiseCheckerConfig(enforce_app_exception=True)
        checker = ArchitectureDependencyChecker(config, raise_checker_config=raise_config)

        assert checker.raise_checker is not None

    def test_init_without_raise_checker_config(self, tmp_path: Path) -> None:
        backend = _make_backend(tmp_path)
        config = ArchitectureConfig.create_clean_architecture(backend, "myapp")
        checker = ArchitectureDependencyChecker(config)

        assert checker.raise_checker is None

    def test_layer_stats_initialized_for_all_layers(self, tmp_path: Path) -> None:
        backend = _make_backend(tmp_path)
        config = ArchitectureConfig.create_clean_architecture(backend, "myapp")
        checker = ArchitectureDependencyChecker(config)

        for layer_type in config.layers:
            assert layer_type in checker.layer_stats


class TestCreateWithConfig:
    def test_create_with_config_defaults(self, tmp_path: Path) -> None:
        backend = _make_backend(tmp_path)
        checker = ArchitectureDependencyChecker.create_with_config(backend, "myapp")

        assert checker.config.package_name == "myapp"
        assert LayerType.DOMAIN in checker.config.layers
        assert LayerType.USECASE in checker.config.layers
        assert LayerType.INFRASTRUCTURE in checker.config.layers
        assert LayerType.PRESENTATION in checker.config.layers

    def test_create_with_config_custom_names(self, tmp_path: Path) -> None:
        backend = tmp_path / "backend"
        backend.mkdir()
        for name in ("core", "app", "infra", "web", "shared"):
            (backend / name).mkdir()
        checker = ArchitectureDependencyChecker.create_with_config(
            backend,
            "myapp",
            domain_name="core",
            usecase_name="app",
            infrastructure_name="infra",
            presentation_name="web",
            application_name="shared",
        )

        assert LayerType.APPLICATION in checker.config.layers

    def test_create_with_config_with_options(self, tmp_path: Path) -> None:
        backend = _make_backend(tmp_path)
        agg_config = AggregateConfig(aggregates={"Order": ["OrderItem"]})
        raise_config = RaiseCheckerConfig(enforce_app_exception=True)

        checker = ArchitectureDependencyChecker.create_with_config(
            backend,
            "myapp",
            anemic_threshold=3,
            aggregate_config=agg_config,
            isp_threshold=50.0,
            check_isp=True,
            isp_excluded_interfaces=["IExcluded"],
            raise_checker_config=raise_config,
        )

        assert checker.aggregate_checker is not None
        assert checker.isp_checker is not None
        assert checker.raise_checker is not None


class TestCheckFile:
    def test_check_file_domain_python_file(self, tmp_path: Path) -> None:
        backend = _make_backend(tmp_path)
        domain_dir = backend / "domain" / "entities"
        py_file = domain_dir / "user.py"
        py_file.write_text("class User:\n    pass\n", encoding="utf-8")

        config = ArchitectureConfig.create_clean_architecture(backend, "myapp")
        checker = ArchitectureDependencyChecker(config)
        checker.check_file(py_file)

        assert isinstance(checker.violations, list)

    def test_check_file_with_dependency_violation(self, tmp_path: Path) -> None:
        backend = _make_backend(tmp_path)
        domain_dir = backend / "domain" / "entities"
        py_file = domain_dir / "bad.py"
        py_file.write_text(
            "from myapp.infrastructure.repos import SomeRepo\n",
            encoding="utf-8",
        )

        config = ArchitectureConfig.create_clean_architecture(backend, "myapp")
        checker = ArchitectureDependencyChecker(config)
        checker.check_file(py_file)

        assert len(checker.violations) == 1

    def test_check_file_collects_raise_violations(self, tmp_path: Path) -> None:
        backend = _make_backend(tmp_path)
        domain_dir = backend / "domain" / "entities"
        py_file = domain_dir / "entity.py"
        py_file.write_text("def fn():\n    raise ValueError('bad')\n", encoding="utf-8")

        raise_config = RaiseCheckerConfig(enforce_app_exception=True)
        config = ArchitectureConfig.create_clean_architecture(backend, "myapp")
        checker = ArchitectureDependencyChecker(config, raise_checker_config=raise_config)
        checker.check_file(py_file)

        assert len(checker.raise_violations) == 1


class TestValidateDirectoryStructure:
    def test_validate_structure_with_missing_subdirs(self, tmp_path: Path) -> None:
        backend = _make_backend(tmp_path, with_subdirs=False)
        config = ArchitectureConfig.create_clean_architecture(backend, "myapp")
        checker = ArchitectureDependencyChecker(config)

        errors = checker.validate_directory_structure()

        assert len(errors) > 0

    def test_validate_structure_with_complete_dirs(self, tmp_path: Path) -> None:
        backend = _make_backend(tmp_path, with_subdirs=True)
        config = ArchitectureConfig.create_clean_architecture(backend, "myapp")
        checker = ArchitectureDependencyChecker(config)

        errors = checker.validate_directory_structure()

        assert errors == []


class TestCheckAllFiles:
    def test_check_all_files_empty_layers(self, tmp_path: Path) -> None:
        backend = _make_backend(tmp_path)
        config = ArchitectureConfig.create_clean_architecture(backend, "myapp")
        checker = ArchitectureDependencyChecker(config)

        checker.check_all_files()

        assert checker.violations == []

    def test_check_all_files_collects_violations(self, tmp_path: Path) -> None:
        backend = _make_backend(tmp_path)
        domain_dir = backend / "domain" / "entities"
        (domain_dir / "bad.py").write_text(
            "from myapp.infrastructure.repos import X\n",
            encoding="utf-8",
        )

        config = ArchitectureConfig.create_clean_architecture(backend, "myapp")
        checker = ArchitectureDependencyChecker(config)
        checker.check_all_files()

        assert len(checker.violations) == 1


class TestTestCodeHandling:
    def test_setup_test_config(self, tmp_path: Path) -> None:
        backend = _make_backend(tmp_path)
        tests_root = tmp_path / "tests"
        tests_root.mkdir()
        for sub in ("unit/domain", "unit/usecase", "unit/infrastructure", "unit/presentation"):
            (tests_root / sub).mkdir(parents=True)

        config = ArchitectureConfig.create_clean_architecture(backend, "myapp")
        checker = ArchitectureDependencyChecker(config)
        checker.setup_test_config(tests_root)

        assert checker.test_config is not None
        assert len(checker.test_layer_stats) > 0

    def test_check_test_file(self, tmp_path: Path) -> None:
        backend = _make_backend(tmp_path)
        tests_root = tmp_path / "tests"
        tests_root.mkdir()
        for sub in ("unit/domain", "unit/usecase", "unit/infrastructure", "unit/presentation"):
            (tests_root / sub).mkdir(parents=True)

        test_file = tests_root / "unit" / "domain" / "test_user.py"
        test_file.write_text("def test_something():\n    pass\n", encoding="utf-8")

        config = ArchitectureConfig.create_clean_architecture(backend, "myapp")
        checker = ArchitectureDependencyChecker(config)
        checker.setup_test_config(tests_root)
        checker.check_test_file(test_file)

        assert isinstance(checker.test_violations, list)

    def test_validate_test_directory_structure(self, tmp_path: Path) -> None:
        backend = _make_backend(tmp_path)
        tests_root = tmp_path / "tests"
        tests_root.mkdir()
        for sub in ("unit/domain", "unit/usecase", "unit/infrastructure", "unit/presentation"):
            (tests_root / sub).mkdir(parents=True)

        config = ArchitectureConfig.create_clean_architecture(backend, "myapp")
        checker = ArchitectureDependencyChecker(config)
        checker.setup_test_config(tests_root)

        errors = checker.validate_test_directory_structure()

        assert isinstance(errors, list)

    def test_check_all_test_files(self, tmp_path: Path) -> None:
        backend = _make_backend(tmp_path)
        tests_root = tmp_path / "tests"
        tests_root.mkdir()
        for sub in ("unit/domain", "unit/usecase", "unit/infrastructure", "unit/presentation"):
            (tests_root / sub).mkdir(parents=True)

        config = ArchitectureConfig.create_clean_architecture(backend, "myapp")
        checker = ArchitectureDependencyChecker(config)
        checker.setup_test_config(tests_root)
        checker.check_all_test_files()

        assert isinstance(checker.test_violations, list)


class TestFormatViolations:
    def test_format_violations_no_violations(self, tmp_path: Path) -> None:
        backend = _make_backend(tmp_path)
        config = ArchitectureConfig.create_clean_architecture(backend, "myapp")
        checker = ArchitectureDependencyChecker(config)

        result = checker.format_violations()

        assert isinstance(result, str)

    def test_format_violations_with_raise_violation(self, tmp_path: Path) -> None:
        backend = _make_backend(tmp_path)
        domain_dir = backend / "domain" / "entities"
        py_file = domain_dir / "entity.py"
        py_file.write_text("def fn():\n    raise ValueError('bad')\n", encoding="utf-8")

        raise_config = RaiseCheckerConfig(enforce_app_exception=True)
        config = ArchitectureConfig.create_clean_architecture(backend, "myapp")
        checker = ArchitectureDependencyChecker(config, raise_checker_config=raise_config)
        checker.check_all_files()
        result = checker.format_violations()

        assert isinstance(result, str)
        assert "ValueError" in result

    def test_format_violations_with_isp_config(self, tmp_path: Path) -> None:
        backend = _make_backend(tmp_path)
        config = ArchitectureConfig.create_clean_architecture(backend, "myapp")
        checker = ArchitectureDependencyChecker(config, check_isp=True)

        result = checker.format_violations()

        assert isinstance(result, str)
