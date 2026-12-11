"""Table and main tests for scripts.audit.codebase.count_codebase."""

from __future__ import annotations

import types
from pathlib import Path

import pytest

from scripts.audit.codebase import count_codebase
from scripts.audit.codebase.count_codebase import count_lines, parse_args, resolve_optional_path


class TestMainTableGeneration:
    """Integration tests for main function table generation with suffix filters."""

    def test_backend_table_filters_py_files_only(self, tmp_path: Path) -> None:
        """Verify backend table only counts .py files and ignores others."""
        # Set up mock repository structure
        filomesa_dir = tmp_path / "filomesa"
        filomesa_dir.mkdir()

        # Create .py files
        (filomesa_dir / "app.py").write_text("line1\nline2\n", encoding="utf-8")
        (filomesa_dir / "config.py").write_text("line1\n", encoding="utf-8")

        # Create non-.py files (should be ignored)
        (filomesa_dir / "README.md").write_text("line1\nline2\nline3\n", encoding="utf-8")
        (filomesa_dir / "data.json").write_text("{}\n", encoding="utf-8")

        # Count backend files using the same logic as main()
        count = count_lines(filomesa_dir, lambda p: p.suffix == ".py")
        assert count == 3  # Only .py files

    def test_backend_layers_filtered_by_suffix(self, tmp_path: Path) -> None:
        """Verify backend layers count only .py files within specific directories."""
        filomesa_dir = tmp_path / "filomesa"
        filomesa_dir.mkdir()

        # Create domain layer
        domain_dir = filomesa_dir / "domain"
        domain_dir.mkdir()
        (domain_dir / "model.py").write_text("line1\nline2\n", encoding="utf-8")
        (domain_dir / "schema.py").write_text("line1\n", encoding="utf-8")
        (domain_dir / "README.md").write_text("line1\nline2\nline3\n", encoding="utf-8")

        # Count should only include .py files
        count = count_lines(domain_dir, lambda p: p.suffix == ".py")
        assert count == 3

    def test_backend_test_excludes_script_tests(self, tmp_path: Path) -> None:
        """Verify backend test count excludes tests/unit/scripts/ directory."""
        tests_dir = tmp_path / "tests"
        tests_dir.mkdir()

        # Create backend tests
        unit_dir = tests_dir / "unit"
        unit_dir.mkdir()
        (unit_dir / "test_backend.py").write_text("line1\nline2\n", encoding="utf-8")

        # Create script tests (should be excluded)
        scripts_test_dir = unit_dir / "scripts"
        scripts_test_dir.mkdir()
        (scripts_test_dir / "test_script.py").write_text("line1\nline2\nline3\n", encoding="utf-8")

        # Count backend tests (excluding script tests)
        count = count_lines(
            tests_dir,
            lambda p: p.suffix == ".py" and "tests/unit/scripts/" not in str(p),
        )
        assert count == 2

    def test_scripts_python_counts_py_files(self, tmp_path: Path) -> None:
        """Verify scripts table counts .py files in scripts directory."""
        scripts_dir = tmp_path / "scripts"
        scripts_dir.mkdir()

        # Create Python scripts
        (scripts_dir / "deploy.py").write_text("line1\nline2\n", encoding="utf-8")
        (scripts_dir / "build.py").write_text("line1\n", encoding="utf-8")

        # Create non-Python files
        (scripts_dir / "deploy.sh").write_text("#!/bin/bash\necho hello\n", encoding="utf-8")

        count = count_lines(scripts_dir, lambda p: p.suffix == ".py")
        assert count == 3

    def test_scripts_js_ts_excludes_test_files(self, tmp_path: Path) -> None:
        """Verify scripts JS/TS table excludes .test.ts and .test.js files."""
        scripts_dir = tmp_path / "scripts"
        scripts_dir.mkdir()

        # Create production files
        (scripts_dir / "build.ts").write_text("line1\nline2\n", encoding="utf-8")
        (scripts_dir / "deploy.js").write_text("line1\n", encoding="utf-8")

        # Create test files (should be excluded)
        (scripts_dir / "build.test.ts").write_text("line1\nline2\nline3\n", encoding="utf-8")
        (scripts_dir / "deploy.test.js").write_text("line1\nline2\n", encoding="utf-8")

        # Count production files only
        js_ts_suffixes = {".js", ".ts"}
        count = count_lines(
            scripts_dir,
            lambda p: (
                p.suffix in js_ts_suffixes and not p.name.endswith(".test.ts") and not p.name.endswith(".test.js")
            ),
        )
        assert count == 3

    def test_scripts_js_ts_separates_by_extension(self, tmp_path: Path) -> None:
        """Verify scripts can separately count .ts and .js files."""
        scripts_dir = tmp_path / "scripts"
        scripts_dir.mkdir()

        (scripts_dir / "file1.ts").write_text("line1\nline2\n", encoding="utf-8")
        (scripts_dir / "file2.ts").write_text("line1\n", encoding="utf-8")
        (scripts_dir / "file1.js").write_text("line1\nline2\nline3\n", encoding="utf-8")

        ts_count = count_lines(
            scripts_dir,
            lambda p: p.suffix == ".ts" and not p.name.endswith(".test.ts"),
        )
        assert ts_count == 3

        js_count = count_lines(
            scripts_dir,
            lambda p: p.suffix == ".js" and not p.name.endswith(".test.js"),
        )
        assert js_count == 3

    def test_scripts_test_files_counted_separately(self, tmp_path: Path) -> None:
        """Verify test files are counted in separate category."""
        scripts_dir = tmp_path / "scripts"
        scripts_dir.mkdir()

        (scripts_dir / "util.test.ts").write_text("line1\nline2\n", encoding="utf-8")
        (scripts_dir / "helper.test.js").write_text("line1\n", encoding="utf-8")

        count = count_lines(
            scripts_dir,
            lambda p: p.name.endswith(".test.ts") or p.name.endswith(".test.js"),
        )
        assert count == 3

    def test_scripts_shell_counts_sh_files(self, tmp_path: Path) -> None:
        """Verify shell script table counts .sh files."""
        scripts_dir = tmp_path / "scripts"
        scripts_dir.mkdir()

        (scripts_dir / "deploy.sh").write_text("#!/bin/bash\necho 'deploy'\n", encoding="utf-8")
        (scripts_dir / "build.sh").write_text("#!/bin/bash\necho 'build'\n", encoding="utf-8")
        (scripts_dir / "util.py").write_text("print('ignored')\n", encoding="utf-8")

        count = count_lines(scripts_dir, lambda p: p.suffix == ".sh")
        assert count == 4

    def test_frontend_tsx_excludes_tests_and_test_utils(self, tmp_path: Path) -> None:
        """Verify frontend .tsx count excludes .test.tsx and test-utils directory."""
        frontend_dir = tmp_path / "frontend" / "src"
        frontend_dir.mkdir(parents=True)

        # Production files
        (frontend_dir / "App.tsx").write_text("line1\nline2\n", encoding="utf-8")

        # Test files (excluded)
        (frontend_dir / "App.test.tsx").write_text("line1\nline2\nline3\n", encoding="utf-8")

        # Test utils (excluded)
        test_utils_dir = frontend_dir / "test-utils"
        test_utils_dir.mkdir()
        (test_utils_dir / "helper.tsx").write_text("line1\n", encoding="utf-8")

        count = count_lines(
            frontend_dir.parent,
            lambda p: p.suffix == ".tsx" and not p.name.endswith(".test.tsx") and "test-utils" not in p.parts,
        )
        assert count == 2

    def test_frontend_ts_excludes_generated_and_tests(self, tmp_path: Path) -> None:
        """Verify frontend .ts count excludes .gen.ts, .test.ts, and test-utils."""
        frontend_dir = tmp_path / "frontend" / "src"
        frontend_dir.mkdir(parents=True)

        # Production files
        (frontend_dir / "utils.ts").write_text("line1\nline2\n", encoding="utf-8")

        # Generated files (excluded)
        (frontend_dir / "api.gen.ts").write_text("line1\nline2\nline3\n", encoding="utf-8")

        # Test files (excluded)
        (frontend_dir / "utils.test.ts").write_text("line1\n", encoding="utf-8")

        # Test utils (excluded)
        test_utils_dir = frontend_dir / "test-utils"
        test_utils_dir.mkdir()
        (test_utils_dir / "mock.ts").write_text("line1\nline2\n", encoding="utf-8")

        count = count_lines(
            frontend_dir.parent,
            lambda p: (
                p.suffix == ".ts"
                and not p.name.endswith(".gen.ts")
                and not p.name.endswith(".test.ts")
                and "test-utils" not in p.parts
            ),
        )
        assert count == 2

    def test_frontend_generated_files_counted_separately(self, tmp_path: Path) -> None:
        """Verify .gen.ts files are counted in separate category."""
        frontend_dir = tmp_path / "frontend" / "src"
        frontend_dir.mkdir(parents=True)

        (frontend_dir / "api.gen.ts").write_text("line1\nline2\n", encoding="utf-8")
        (frontend_dir / "types.gen.ts").write_text("line1\n", encoding="utf-8")
        (frontend_dir / "utils.ts").write_text("line1\nline2\nline3\n", encoding="utf-8")

        count = count_lines(frontend_dir.parent, lambda p: p.name.endswith(".gen.ts"))
        assert count == 3

    def test_frontend_test_files_counted(self, tmp_path: Path) -> None:
        """Verify frontend test files are counted correctly."""
        frontend_dir = tmp_path / "frontend" / "src"
        frontend_dir.mkdir(parents=True)

        (frontend_dir / "App.test.tsx").write_text("line1\nline2\n", encoding="utf-8")
        (frontend_dir / "utils.test.ts").write_text("line1\n", encoding="utf-8")

        count = count_lines(
            frontend_dir.parent,
            lambda p: p.name.endswith(".test.ts") or p.name.endswith(".test.tsx"),
        )
        assert count == 3

    def test_frontend_test_utils_counted_separately(self, tmp_path: Path) -> None:
        """Verify test-utils directory is counted separately."""
        frontend_dir = tmp_path / "frontend" / "src"
        test_utils_dir = frontend_dir / "test-utils"
        test_utils_dir.mkdir(parents=True)

        (test_utils_dir / "mock.ts").write_text("line1\nline2\n", encoding="utf-8")
        (test_utils_dir / "helper.tsx").write_text("line1\n", encoding="utf-8")
        (test_utils_dir / "setup.test.ts").write_text("line1\nline2\nline3\n", encoding="utf-8")

        # Count test-utils excluding test files
        count = count_lines(
            frontend_dir.parent,
            lambda p: (
                "test-utils" in p.parts
                and (p.suffix == ".ts" or p.suffix == ".tsx")
                and not p.name.endswith(".test.ts")
                and not p.name.endswith(".test.tsx")
            ),
        )
        assert count == 3


class TestCountCodebaseMain:
    """Tests for main entrypoint helpers."""

    def test_parse_args_defaults(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(
            "sys.argv",
            [
                "count_codebase.py",
                "--section",
                "backend",
                "--backend-dir",
                "filomesa",
                "--tests-dir",
                "tests",
                "--scripts-dir",
                "scripts",
                "--frontend-dir",
                "frontend",
            ],
        )
        args = parse_args()
        assert args.section == "backend"
        assert args.backend_coverage is None
        assert args.scripts_python_coverage is None
        assert args.scripts_ts_coverage is None
        assert args.frontend_coverage is None

    def test_resolve_optional_path(self, tmp_path: Path) -> None:
        base = tmp_path / "repo"
        base.mkdir()
        relative = Path("coverage.xml")
        absolute = base / "abs.xml"
        assert resolve_optional_path(None, base) is None
        assert resolve_optional_path(absolute, base) == absolute
        assert resolve_optional_path(relative, base) == (base / relative).resolve()

    def test_main_renders_only_requested_section(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        namespace = types.SimpleNamespace(
            section="backend",
            backend_dir=tmp_path / "filomesa",
            tests_dir=tmp_path / "tests",
            scripts_dir=tmp_path / "scripts",
            frontend_dir=tmp_path / "frontend",
            backend_coverage=None,
            scripts_python_coverage=None,
            scripts_ts_coverage=None,
            frontend_coverage=None,
            backend_junit=None,
            scripts_python_junit=None,
            scripts_ts_junit=None,
            frontend_junit=None,
        )

        monkeypatch.setattr(count_codebase, "__file__", str(tmp_path / "scripts" / "count_codebase.py"))
        monkeypatch.setattr(count_codebase, "parse_args", lambda: namespace)

        count_codebase.main()

        output = capsys.readouterr().out
        assert "Python Backend" in output
        assert "scripts-python" not in output
        assert "JavaScript / TypeScript" not in output
        assert "TypeScript Frontend" not in output

    def test_main_runs_on_minimal_repo(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        repo_root = tmp_path / "repo"
        scripts_dir = repo_root / "scripts"
        scripts_dir.mkdir(parents=True)
        (scripts_dir / "count_codebase.py").write_text("# stub\n", encoding="utf-8")
        (scripts_dir / "script.py").write_text("line1\n", encoding="utf-8")
        (scripts_dir / "script.sh").write_text("#!/bin/sh\necho ok\n", encoding="utf-8")
        (scripts_dir / "script.ts").write_text("line1\n", encoding="utf-8")
        (scripts_dir / "script.test.ts").write_text("line1\n", encoding="utf-8")
        (scripts_dir / "script.js").write_text("line1\n", encoding="utf-8")

        backend_dir = repo_root / "filomesa"
        (backend_dir / "domain").mkdir(parents=True)
        (backend_dir / "usecase").mkdir()
        (backend_dir / "infrastructure").mkdir()
        (backend_dir / "domain" / "model.py").write_text("line1\n", encoding="utf-8")
        (backend_dir / "usecase" / "service.py").write_text("line1\n", encoding="utf-8")
        (backend_dir / "infrastructure" / "repo.py").write_text("line1\n", encoding="utf-8")
        # Intentionally skip "presentation" to exercise missing layer handling.

        unit_dir = repo_root / "tests" / "unit"
        unit_dir.mkdir(parents=True)
        (unit_dir / "test_backend.py").write_text("line1\n", encoding="utf-8")

        frontend_dir = repo_root / "frontend" / "src"
        frontend_dir.mkdir(parents=True)
        (frontend_dir / "App.tsx").write_text("line1\n", encoding="utf-8")
        (frontend_dir / "App.test.tsx").write_text("line1\n", encoding="utf-8")
        (frontend_dir / "utils.ts").write_text("line1\n", encoding="utf-8")
        (frontend_dir / "api.gen.ts").write_text("line1\n", encoding="utf-8")
        (frontend_dir / "utils.test.ts").write_text("line1\n", encoding="utf-8")
        test_utils = frontend_dir / "test-utils"
        test_utils.mkdir()
        (test_utils / "helper.tsx").write_text("line1\n", encoding="utf-8")
        (test_utils / "mock.ts").write_text("line1\n", encoding="utf-8")
        (test_utils / "setup.test.ts").write_text("line1\n", encoding="utf-8")

        namespace = types.SimpleNamespace(
            backend_dir=backend_dir,
            tests_dir=repo_root / "tests",
            scripts_dir=scripts_dir,
            frontend_dir=repo_root / "frontend",
            backend_coverage=None,
            scripts_python_coverage=None,
            scripts_ts_coverage=None,
            frontend_coverage=None,
            backend_junit=None,
            scripts_python_junit=None,
            scripts_ts_junit=None,
            frontend_junit=None,
        )

        monkeypatch.setattr(count_codebase, "__file__", str(scripts_dir / "count_codebase.py"))
        monkeypatch.setattr(count_codebase, "parse_args", lambda: namespace)

        count_codebase.main()

        output = capsys.readouterr().out
        assert "Codebase Line Count Analysis" in output
        for title in (
            "Python Backend",
            "Scripts (Python)",
            "Scripts (JavaScript / TypeScript)",
            "TypeScript Frontend",
        ):
            assert title in output
        assert "Documentation" not in output
        # This layout contains script.sh, so the optional shell table must be rendered.
        assert "Scripts (Shell)" in output

    def test_main_runs_with_script_tests_dir(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        repo_root = tmp_path / "repo"
        scripts_dir = repo_root / "scripts"
        scripts_dir.mkdir(parents=True)
        (scripts_dir / "count_codebase.py").write_text("# stub\n", encoding="utf-8")

        backend_dir = repo_root / "filomesa"
        (backend_dir / "domain").mkdir(parents=True)
        (backend_dir / "usecase").mkdir()
        (backend_dir / "infrastructure").mkdir()
        (backend_dir / "presentation").mkdir()
        (backend_dir / "domain" / "model.py").write_text("line1\n", encoding="utf-8")

        scripts_tests_dir = repo_root / "tests" / "unit" / "scripts"
        scripts_tests_dir.mkdir(parents=True)
        (scripts_tests_dir / "test_script.py").write_text("line1\n", encoding="utf-8")

        frontend_dir = repo_root / "frontend" / "src"
        frontend_dir.mkdir(parents=True)
        (frontend_dir / "App.tsx").write_text("line1\n", encoding="utf-8")

        namespace = types.SimpleNamespace(
            backend_dir=backend_dir,
            tests_dir=repo_root / "tests",
            scripts_dir=scripts_dir,
            frontend_dir=repo_root / "frontend",
            backend_coverage=None,
            scripts_python_coverage=None,
            scripts_ts_coverage=None,
            frontend_coverage=None,
            backend_junit=None,
            scripts_python_junit=None,
            scripts_ts_junit=None,
            frontend_junit=None,
        )

        monkeypatch.setattr(count_codebase, "__file__", str(scripts_dir / "count_codebase.py"))
        monkeypatch.setattr(count_codebase, "parse_args", lambda: namespace)

        count_codebase.main()

        output = capsys.readouterr().out
        assert "Codebase Line Count Analysis" in output
        for title in (
            "Python Backend",
            "Scripts (Python)",
            "Scripts (JavaScript / TypeScript)",
            "TypeScript Frontend",
        ):
            assert title in output
        assert "Documentation" not in output
        # This layout has no .sh file, so the optional shell table must not be rendered.
        assert "Scripts (Shell)" not in output
