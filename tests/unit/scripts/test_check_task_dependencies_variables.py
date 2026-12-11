"""Tests for Taskfile variable resolution in the dependency checker."""

from pathlib import Path

from scripts.packages.dependency_checker.checker_base import DependencyCheckerBase


class TestTaskVariableResolution:
    """Tests for Taskfile variable extraction and resolution."""

    def test_task_vars_resolve_nested_placeholders_and_leave_unknowns(self, tmp_project: Path) -> None:
        """Taskfile vars should resolve recursively without erasing unknown placeholders."""
        checker = DependencyCheckerBase(tmp_project)

        resolved = checker.resolve_task_vars(
            {
                "ROOT": "tests",
                "E2E": "{{.ROOT}}/e2e",
                "SOURCES": "{{.E2E}}/**/*.py {{.MISSING}}",
            }
        )

        assert resolved == {
            "ROOT": "tests",
            "E2E": "tests/e2e",
            "SOURCES": "tests/e2e/**/*.py {{.MISSING}}",
        }

    def test_task_vars_cycle_resolution_terminates_with_original_value(self, tmp_project: Path) -> None:
        """Cyclic Taskfile vars should not recurse forever."""
        checker = DependencyCheckerBase(tmp_project)

        resolved = checker.resolve_task_vars({"A": "{{.B}}/a", "B": "{{.A}}/b"})

        assert resolved == {"A": "{{.B}}/a/b/a", "B": "{{.B}}/a/b"}

    def test_extract_task_vars_ignores_non_mapping_and_non_string_values(self, tmp_project: Path) -> None:
        """Only string Taskfile vars participate in source resolution."""
        checker = DependencyCheckerBase(tmp_project)

        assert checker.extract_task_vars({"vars": ["not", "a", "mapping"]}) == {}
        assert checker.extract_task_vars({"vars": {"ROOT": "tests", "COUNT": 2}}) == {"ROOT": "tests"}
