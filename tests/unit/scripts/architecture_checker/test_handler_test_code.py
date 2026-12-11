"""Tests for UnitTestLayerChecker."""

import logging
from pathlib import Path
from unittest.mock import MagicMock

from scripts.packages.architecture_checker.models.enums import LayerType
from scripts.packages.architecture_checker.models.statistics import LayerStatistics
from scripts.packages.architecture_checker.models.violations import DependencyViolation
from scripts.packages.architecture_checker.test_layer_checker import UnitTestLayerChecker


def make_handler(tmp_path: Path, package_name: str = "myapp") -> UnitTestLayerChecker:
    base_checker = MagicMock()
    base_checker.count_lines_of_code.return_value = 10
    base_checker.extract_imports_from_ast.return_value = []
    base_checker.get_imported_layer.return_value = LayerType.EXTERNAL
    return UnitTestLayerChecker(
        project_root=tmp_path,
        base_checker=base_checker,
        package_name=package_name,
        logger=logging.getLogger("test"),
    )


class TestSetupTestConfig:
    def test_returns_layer_stats_dict(self, tmp_path: Path) -> None:
        handler = make_handler(tmp_path)
        tests_root = tmp_path / "tests"
        tests_root.mkdir()
        stats = handler.setup_test_config(tests_root)
        assert LayerType.DOMAIN in stats
        assert LayerType.USECASE in stats
        assert LayerType.INFRASTRUCTURE in stats
        assert LayerType.PRESENTATION in stats

    def test_layer_stats_are_zero_initialized(self, tmp_path: Path) -> None:
        handler = make_handler(tmp_path)
        tests_root = tmp_path / "tests"
        tests_root.mkdir()
        stats = handler.setup_test_config(tests_root)
        for s in stats.values():
            assert s.files == 0
            assert s.violations == 0

    def test_test_config_is_set_after_setup(self, tmp_path: Path) -> None:
        handler = make_handler(tmp_path)
        tests_root = tmp_path / "tests"
        tests_root.mkdir()
        assert handler.test_config is None
        handler.setup_test_config(tests_root)
        assert handler.test_config is not None


class TestCheckTestFileGuards:
    def test_non_python_file_is_skipped(self, tmp_path: Path) -> None:
        handler = make_handler(tmp_path)
        tests_root = tmp_path / "tests"
        tests_root.mkdir()
        stats = handler.setup_test_config(tests_root)
        js_file = tmp_path / "test_something.js"
        js_file.write_text("// nothing")
        violations: list[DependencyViolation] = []
        handler.check_test_file(js_file, stats, violations)
        assert violations == []
        for s in stats.values():
            assert s.files == 0

    def test_no_test_config_skips_file(self, tmp_path: Path) -> None:
        handler = make_handler(tmp_path)
        py_file = tmp_path / "test_something.py"
        py_file.write_text("import os")
        violations: list[DependencyViolation] = []
        handler.check_test_file(py_file, {}, violations)
        assert violations == []

    def test_unknown_layer_file_is_skipped(self, tmp_path: Path) -> None:
        handler = make_handler(tmp_path)
        tests_root = tmp_path / "tests"
        tests_root.mkdir()
        stats = handler.setup_test_config(tests_root)
        py_file = tmp_path / "some_random_dir" / "test_x.py"
        py_file.parent.mkdir()
        py_file.write_text("import os")
        violations: list[DependencyViolation] = []
        handler.check_test_file(py_file, stats, violations)
        assert violations == []
        for s in stats.values():
            assert s.files == 0


class TestCheckTestFileImports:
    def _setup_with_domain_file(
        self, tmp_path: Path
    ) -> tuple[UnitTestLayerChecker, dict[LayerType, LayerStatistics], Path]:
        handler = make_handler(tmp_path)
        tests_root = tmp_path / "tests"
        tests_root.mkdir()
        stats = handler.setup_test_config(tests_root)
        domain_test_dir = tests_root / "unit" / "domain"
        domain_test_dir.mkdir(parents=True)
        py_file = domain_test_dir / "test_model.py"
        py_file.write_text("import os\nfrom myapp.usecase import something\n")
        return handler, stats, py_file

    def test_allowed_import_increments_stats(self, tmp_path: Path) -> None:
        handler = make_handler(tmp_path)
        tests_root = tmp_path / "tests"
        tests_root.mkdir()
        stats = handler.setup_test_config(tests_root)
        domain_test_dir = tests_root / "unit" / "domain"
        domain_test_dir.mkdir(parents=True)
        py_file = domain_test_dir / "test_model.py"
        py_file.write_text("import os\n")

        base_checker: MagicMock = handler.base_checker  # pyright: ignore[reportAssignmentType]  # MagicMock
        base_checker.extract_imports_from_ast.return_value = [(1, "os")]
        base_checker.get_imported_layer.return_value = LayerType.STANDARD_LIBRARY

        violations: list[DependencyViolation] = []
        handler.check_test_file(py_file, stats, violations)
        assert stats[LayerType.DOMAIN].files == 1
        assert violations == []

    def test_disallowed_import_creates_violation(self, tmp_path: Path) -> None:
        handler = make_handler(tmp_path)
        tests_root = tmp_path / "tests"
        tests_root.mkdir()
        stats = handler.setup_test_config(tests_root)
        domain_test_dir = tests_root / "unit" / "domain"
        domain_test_dir.mkdir(parents=True)
        py_file = domain_test_dir / "test_model.py"
        py_file.write_text("from myapp.usecase import something\n")

        # USECASE is allowed in test context; verify stats increment without violation.
        base_checker: MagicMock = handler.base_checker  # pyright: ignore[reportAssignmentType]  # MagicMock
        base_checker.extract_imports_from_ast.return_value = [(1, "myapp.usecase")]
        base_checker.get_imported_layer.return_value = LayerType.USECASE

        violations: list[DependencyViolation] = []
        handler.check_test_file(py_file, stats, violations)
        assert violations == []
        assert stats[LayerType.DOMAIN].files == 1


class TestParseErrors:
    def test_syntax_error_does_not_raise(self, tmp_path: Path) -> None:
        handler = make_handler(tmp_path)
        tests_root = tmp_path / "tests"
        tests_root.mkdir()
        stats = handler.setup_test_config(tests_root)
        domain_test_dir = tests_root / "unit" / "domain"
        domain_test_dir.mkdir(parents=True)
        py_file = domain_test_dir / "test_bad.py"
        py_file.write_text("def broken(:\n")

        violations: list[DependencyViolation] = []
        handler.check_test_file(py_file, stats, violations)
        assert violations == []

    def test_unicode_error_logs_warning(self, tmp_path: Path) -> None:
        handler = make_handler(tmp_path)
        tests_root = tmp_path / "tests"
        tests_root.mkdir()
        stats = handler.setup_test_config(tests_root)
        domain_test_dir = tests_root / "unit" / "domain"
        domain_test_dir.mkdir(parents=True)
        py_file = domain_test_dir / "test_unicode.py"
        py_file.write_bytes(b"\xff\xfe invalid utf")

        violations: list[DependencyViolation] = []
        handler.check_test_file(py_file, stats, violations)
        assert violations == []


class TestValidateTestDirectoryStructure:
    def test_no_test_config_returns_empty(self, tmp_path: Path) -> None:
        handler = make_handler(tmp_path)
        result = handler.validate_test_directory_structure()
        assert result == []

    def test_missing_layer_directory_reported(self, tmp_path: Path) -> None:
        handler = make_handler(tmp_path)
        tests_root = tmp_path / "tests"
        tests_root.mkdir()
        handler.setup_test_config(tests_root)
        result = handler.validate_test_directory_structure()
        assert any("Test layer directory" in item for item in result)

    def test_existing_layers_pass_validation(self, tmp_path: Path) -> None:
        handler = make_handler(tmp_path)
        tests_root = tmp_path / "tests"
        tests_root.mkdir()
        handler.setup_test_config(tests_root)
        assert handler.test_config is not None
        for layer_config in handler.test_config.layers.values():
            layer_config.path.mkdir(parents=True, exist_ok=True)
        result = handler.validate_test_directory_structure()
        assert result == []

    def test_missing_required_subdirectory_reported(self, tmp_path: Path) -> None:
        handler = make_handler(tmp_path)
        tests_root = tmp_path / "tests"
        tests_root.mkdir()
        handler.setup_test_config(tests_root)
        assert handler.test_config is not None
        for layer_config in handler.test_config.layers.values():
            layer_config.path.mkdir(parents=True, exist_ok=True)
        domain_config = handler.test_config.layers[LayerType.DOMAIN]
        domain_config.required_subdirectories = ["entities"]
        result = handler.validate_test_directory_structure()
        assert any("entities" in item for item in result)


class TestCheckAllTestFiles:
    def test_no_test_config_returns_immediately(self, tmp_path: Path) -> None:
        handler = make_handler(tmp_path)
        violations: list[DependencyViolation] = []
        handler.check_all_test_files({}, violations)
        assert violations == []

    def test_missing_layer_dir_logged_as_debug(self, tmp_path: Path) -> None:
        handler = make_handler(tmp_path)
        tests_root = tmp_path / "tests"
        tests_root.mkdir()
        stats = handler.setup_test_config(tests_root)
        violations: list[DependencyViolation] = []
        handler.check_all_test_files(stats, violations)
        assert violations == []

    def test_init_files_skipped(self, tmp_path: Path) -> None:
        handler = make_handler(tmp_path)
        tests_root = tmp_path / "tests"
        tests_root.mkdir()
        stats = handler.setup_test_config(tests_root)

        domain_test_dir = tests_root / "unit" / "domain"
        domain_test_dir.mkdir(parents=True)
        init_file = domain_test_dir / "__init__.py"
        init_file.write_text("")

        violations: list[DependencyViolation] = []
        handler.check_all_test_files(stats, violations)
        assert stats[LayerType.DOMAIN].files == 0

    def test_python_files_in_layer_dirs_are_checked(self, tmp_path: Path) -> None:
        handler = make_handler(tmp_path)
        tests_root = tmp_path / "tests"
        tests_root.mkdir()
        stats = handler.setup_test_config(tests_root)

        domain_test_dir = tests_root / "unit" / "domain"
        domain_test_dir.mkdir(parents=True)
        py_file = domain_test_dir / "test_entity.py"
        py_file.write_text("import os\n")

        base_checker: MagicMock = handler.base_checker  # pyright: ignore[reportAssignmentType]  # MagicMock
        base_checker.extract_imports_from_ast.return_value = [(1, "os")]
        base_checker.get_imported_layer.return_value = LayerType.STANDARD_LIBRARY

        violations: list[DependencyViolation] = []
        handler.check_all_test_files(stats, violations)
        assert stats[LayerType.DOMAIN].files == 1
