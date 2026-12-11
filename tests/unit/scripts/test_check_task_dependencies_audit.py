"""Tests for check_task_dependencies script - Audit and edge cases."""

from pathlib import Path
from textwrap import dedent

import pytest
import yaml

from scripts.lint.py.repo.check_task_dependencies import DependencyAuditor, main


class TestFullAudit:
    """Tests for full audit process."""

    def test_audit_returns_false_on_violations(self, tmp_project_with_lint_configs: Path) -> None:
        """Test that audit returns False when violations are found."""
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
        (tmp_project_with_lint_configs / "Taskfile.yml").write_text(taskfile_content)
        (tmp_project_with_lint_configs / ".github" / "workflows" / "ci.yml").write_text("jobs: {}")

        auditor = DependencyAuditor(tmp_project_with_lint_configs)
        result = auditor.audit()

        assert result is False
        assert len(auditor.violations) > 0

    def test_audit_returns_true_on_no_violations(self, tmp_project_with_lint_configs: Path) -> None:
        """Test that audit returns True when no violations are found."""
        taskfile_content = dedent("""
            version: '3'
            tasks:
              test:e2e:
                cmds: [task e2e:_core]
        """)
        (tmp_project_with_lint_configs / "Taskfile.yml").write_text(taskfile_content)
        ci_content = dedent("""
            jobs:
              build-and-test-e2e:
                steps:
                  - name: Cache pytest for E2E tests
                    uses: actions/cache@v4
                    with:
                      path: .pytest_cache/e2e
                      key: ${{ runner.os }}-pytest-e2e
        """)
        (tmp_project_with_lint_configs / ".github" / "workflows" / "ci.yml").write_text(ci_content)

        auditor = DependencyAuditor(tmp_project_with_lint_configs)
        result = auditor.audit()

        # Should have no warnings and no violations
        assert result is True
        assert len(auditor.violations) == 0
        assert len(auditor.warnings) == 0


class TestEdgeCases:
    """Tests for edge cases and error handling."""

    def test_missing_taskfile(self, tmp_project_with_lint_configs: Path) -> None:
        """Test handling of missing Taskfile.yml."""
        (tmp_project_with_lint_configs / ".github" / "workflows" / "ci.yml").write_text("jobs: {}")

        auditor = DependencyAuditor(tmp_project_with_lint_configs)

        # Should handle missing file gracefully
        with pytest.raises(FileNotFoundError):
            auditor.check_taskfile()

    def test_malformed_yaml(self, tmp_project_with_lint_configs: Path) -> None:
        """Test handling of malformed YAML."""
        (tmp_project_with_lint_configs / "Taskfile.yml").write_text("invalid: yaml: content:")
        (tmp_project_with_lint_configs / ".github" / "workflows" / "ci.yml").write_text("jobs: {}")

        auditor = DependencyAuditor(tmp_project_with_lint_configs)

        # Should handle malformed YAML gracefully
        with pytest.raises(yaml.YAMLError):
            auditor.check_taskfile()

    def test_empty_taskfile(self, tmp_project_with_lint_configs: Path) -> None:
        """Test handling of empty Taskfile."""
        (tmp_project_with_lint_configs / "Taskfile.yml").write_text("")
        (tmp_project_with_lint_configs / ".github" / "workflows" / "ci.yml").write_text("jobs: {}")

        auditor = DependencyAuditor(tmp_project_with_lint_configs)
        auditor.check_taskfile()

        # Should not crash on empty file
        assert isinstance(auditor.violations, list)

    def test_taskfile_without_tasks_key(self, tmp_project_with_lint_configs: Path) -> None:
        """Test handling of Taskfile without tasks key."""
        (tmp_project_with_lint_configs / "Taskfile.yml").write_text("version: '3'\n")
        (tmp_project_with_lint_configs / ".github" / "workflows" / "ci.yml").write_text("jobs: {}")

        auditor = DependencyAuditor(tmp_project_with_lint_configs)
        auditor.check_taskfile()

        # Should not crash when tasks key is missing
        assert isinstance(auditor.violations, list)

    def test_ci_without_jobs_key(self, tmp_project_with_lint_configs: Path) -> None:
        """Test handling of CI file without jobs key."""
        (tmp_project_with_lint_configs / "Taskfile.yml").write_text("version: '3'\ntasks: {}")
        (tmp_project_with_lint_configs / ".github" / "workflows" / "ci.yml").write_text("name: CI\n")

        auditor = DependencyAuditor(tmp_project_with_lint_configs)
        auditor.check_ci_cache()

        # Should not crash when jobs key is missing
        assert isinstance(auditor.violations, list)


class TestConfigurablePatterns:
    """Tests for configurable pattern parameters."""

    def test_custom_broad_patterns(self, tmp_project_with_lint_configs: Path) -> None:
        """Test using custom broad patterns."""
        taskfile_content = dedent("""
            version: '3'
            tasks:
              build:
                sources:
                  - custom/pattern/**/*
        """)
        (tmp_project_with_lint_configs / "Taskfile.yml").write_text(taskfile_content)
        (tmp_project_with_lint_configs / ".github" / "workflows" / "ci.yml").write_text("jobs: {}")

        # Use custom broad patterns
        auditor = DependencyAuditor(tmp_project_with_lint_configs, broad_patterns=["custom/pattern/**/*"])
        auditor.check_taskfile()

        # Should warn about custom pattern
        assert any("custom/pattern/**/*" in w for w in auditor.warnings)


class TestMainFunction:
    """Tests for main function."""

    def test_main_function_callable(self) -> None:
        """Test that main function is callable."""
        assert callable(main)
