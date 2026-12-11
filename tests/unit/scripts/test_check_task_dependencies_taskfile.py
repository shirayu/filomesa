"""Tests for check_task_dependencies script - Taskfile E2E/build/pattern checks."""

from pathlib import Path
from textwrap import dedent

from scripts.packages.dependency_checker.taskfile_checker import TaskfileChecker


class TestBuildTaskChecks:
    """Tests for build task dependency checking."""

    def test_api_generator_requires_owned_source_directory(self, tmp_project: Path) -> None:
        """Individual renderer entries cannot replace the generator directory contract."""
        taskfile_content = dedent("""
            version: '3'
            tasks:
              build:setup:generate:api:
                sources:
                  - scripts/generate/openapi/fix_openapi_schema.py
                  - scripts/generate/api_contracts/generate_api_contracts.py
                  - scripts/generate/api_contracts/renderers.py
                  - scripts/generate/api_contracts/durable_runtime_renderer.py
                  - scripts/generate/api_contracts/persisted_mutation_renderer.py
                  - scripts/generate/api_contracts/provider_contracts_renderer.py
              build:setup:generate:routes:
                sources:
                  - scripts/generate/routes/generate-routes.js
        """)
        (tmp_project / "Taskfile.yml").write_text(taskfile_content)
        (tmp_project / ".github" / "workflows" / "ci.yml").write_text("jobs: {}")

        checker = TaskfileChecker(tmp_project)
        checker.check()

        assert any("scripts/generate/api_contracts/**/*.py" in v for v in checker.violations)

    def test_api_generator_accepts_owned_source_directory(self, tmp_project: Path) -> None:
        """The generator directory glob covers current and future helper modules."""
        taskfile_content = dedent("""
            version: '3'
            tasks:
              build:setup:generate:api:
                sources:
                  - scripts/generate/openapi/fix_openapi_schema.py
                  - scripts/generate/api_contracts/**/*.py
              build:setup:generate:routes:
                sources:
                  - scripts/generate/routes/generate-routes.js
        """)
        (tmp_project / "Taskfile.yml").write_text(taskfile_content)
        (tmp_project / ".github" / "workflows" / "ci.yml").write_text("jobs: {}")

        checker = TaskfileChecker(tmp_project)
        checker.check()

        assert not checker.violations


class TestFingerprintBoundaries:
    """Tests for structural orchestration fingerprint boundaries."""

    def test_structured_child_task_commands_must_not_have_parent_fingerprints(self, tmp_project: Path) -> None:
        taskfile_content = dedent("""
            version: '3'
            tasks:
              aggregate:
                sources: [Taskfile.yml]
                cmds:
                  - task: leaf
              leaf:
                cmds: [echo leaf]
        """)
        (tmp_project / "Taskfile.yml").write_text(taskfile_content)
        (tmp_project / ".github" / "workflows" / "ci.yml").write_text("jobs: {}")

        checker = TaskfileChecker(tmp_project)
        checker.check()

        assert checker.violations == [
            "Task 'aggregate' must not declare sources/generates around structured child-task commands"
        ]

    def test_structured_child_task_commands_without_fingerprints_pass(self, tmp_project: Path) -> None:
        taskfile_content = dedent("""
            version: '3'
            tasks:
              aggregate:
                cmds:
                  - task: leaf
              leaf:
                cmds: [echo leaf]
        """)
        (tmp_project / "Taskfile.yml").write_text(taskfile_content)
        (tmp_project / ".github" / "workflows" / "ci.yml").write_text("jobs: {}")

        checker = TaskfileChecker(tmp_project)
        checker.check()

        assert not any("must not declare sources/generates" in v for v in checker.violations)

    def test_task_names_and_shell_text_do_not_define_orchestration(self, tmp_project: Path) -> None:
        """The checker does not infer policy from task names or shell commands."""
        taskfile_content = dedent("""
            version: '3'
            tasks:
              test:workflow:
                sources: [examples/workflow/**/*.json]
                generates: [coverage/workflow/coverage.json]
                cmds: [echo workflow]
              shell-wrapper:
                sources: [Taskfile.yml]
                cmds: [task leaf]
        """)
        (tmp_project / "Taskfile.yml").write_text(taskfile_content)
        (tmp_project / ".github" / "workflows" / "ci.yml").write_text("jobs: {}")

        checker = TaskfileChecker(tmp_project)
        checker.check()

        assert not any("structured child-task commands" in violation for violation in checker.violations)

    def test_frontend_build_keeps_explicit_composite_leaf_exception(self, tmp_project: Path) -> None:
        """The documented local frontend build remains fingerprintable."""
        taskfile_content = dedent("""
            version: '3'
            tasks:
              build:frontend:
                sources: [frontend/src/**/*]
                generates: [dist/**]
                cmds:
                  - pnpm exec vite build
                  - task: lint:bundle-size
        """)
        (tmp_project / "Taskfile.yml").write_text(taskfile_content)
        (tmp_project / ".github" / "workflows" / "ci.yml").write_text("jobs: {}")

        checker = TaskfileChecker(tmp_project)
        checker.check()

        assert not any("structured child-task commands" in violation for violation in checker.violations)


class TestBroadPatternChecks:
    """Tests for overly broad pattern detection."""

    def test_broad_frontend_pattern_detected(self, tmp_project: Path) -> None:
        """Test detection of broad frontend/**/* pattern."""
        taskfile_content = dedent("""
            version: '3'
            tasks:
              build:
                sources:
                  - frontend/**/*
                generates:
                  - dist/**
        """)
        (tmp_project / "Taskfile.yml").write_text(taskfile_content)
        (tmp_project / ".github" / "workflows" / "ci.yml").write_text("jobs: {}")

        checker = TaskfileChecker(tmp_project)
        checker.check()

        assert any("broad pattern" in w and "frontend/**/*" in w for w in checker.warnings)

    def test_specific_patterns_not_flagged(self, tmp_project: Path) -> None:
        """Test that specific patterns are not flagged as broad."""
        taskfile_content = dedent("""
            version: '3'
            tasks:
              build:
                sources:
                  - frontend/src/**/*
                  - frontend/index.html
                generates:
                  - dist/**
        """)
        (tmp_project / "Taskfile.yml").write_text(taskfile_content)
        (tmp_project / ".github" / "workflows" / "ci.yml").write_text("jobs: {}")

        checker = TaskfileChecker(tmp_project)
        checker.check()

        # Should not have warnings about broad patterns
        broad_warnings = [w for w in checker.warnings if "broad pattern" in w]
        assert len(broad_warnings) == 0
