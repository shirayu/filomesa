"""Tests for check_task_dependencies script - CI cache checks."""

from pathlib import Path
from textwrap import dedent

import pytest

from scripts.packages.dependency_checker.ci_checker import CIChecker


class TestCICacheChecks:
    """Tests for the closed accelerator-cache contract."""

    def test_lint_job_without_task_cache_is_allowed(self, tmp_project_with_lint_configs: Path) -> None:
        """Lint does not require a result cache."""
        (tmp_project_with_lint_configs / "Taskfile.yml").write_text("version: '3'\ntasks: {}")
        ci_content = dedent(r"""
            jobs:
              lint:
                steps:
                  - name: Run lint suite
                    run: task lint
        """)
        (tmp_project_with_lint_configs / ".github" / "workflows" / "ci.yml").write_text(ci_content)

        checker = CIChecker(tmp_project_with_lint_configs)
        checker.check()

        assert not checker.violations
        assert not checker.warnings

    @pytest.mark.parametrize(
        "cache_path",
        [
            "~/.cache/uv",
            "~/.local/share/pnpm/store",
            "~/.cache/ms-playwright",
            ".pytest_cache/e2e",
            "node_modules/.vite",
            "node_modules/.vitest",
        ],
    )
    def test_approved_accelerator_cache_is_allowed(self, tmp_project_with_lint_configs: Path, cache_path: str) -> None:
        """Dependency, browser, and runner caches are allowed."""
        (tmp_project_with_lint_configs / "Taskfile.yml").write_text("version: '3'\ntasks: {}")
        ci_content = dedent(f"""
            jobs:
              lint:
                steps:
                  - name: Cache accelerator
                    uses: actions/cache@v4
                    with:
                      path: {cache_path}
        """)
        (tmp_project_with_lint_configs / ".github" / "workflows" / "ci.yml").write_text(ci_content)

        checker = CIChecker(tmp_project_with_lint_configs)
        checker.check()

        assert not checker.violations
        assert not checker.warnings

    @pytest.mark.parametrize(
        "forbidden_path",
        [
            ".task",
            "coverage",
            "dist",
            "frontend/src/types",
            "frontend/src/constants/routes.gen.ts",
            "${{ github.workspace }}/coverage",
            "docs/cross-cutting/closed-contract-widening/scope-reference.md",
        ],
    )
    def test_unapproved_cache_paths_are_forbidden(
        self, tmp_project_with_lint_configs: Path, forbidden_path: str
    ) -> None:
        """Only the closed accelerator set can be restored."""
        (tmp_project_with_lint_configs / "Taskfile.yml").write_text("version: '3'\ntasks: {}")
        ci_content = dedent(f"""
            jobs:
              lint:
                steps:
                  - name: Cache result
                    uses: actions/cache@v4
                    with:
                      path: {forbidden_path}
        """)
        (tmp_project_with_lint_configs / ".github" / "workflows" / "ci.yml").write_text(ci_content)

        checker = CIChecker(tmp_project_with_lint_configs)
        checker.check()

        assert f"path '{forbidden_path}' is not an approved accelerator cache" in checker.violations[0]

    def test_cache_hit_condition_is_allowed_in_setup_job(self, tmp_project_with_lint_configs: Path) -> None:
        """The setup job may skip accelerator warm-up work after a cache hit."""
        (tmp_project_with_lint_configs / "Taskfile.yml").write_text("version: '3'\ntasks: {}")
        ci_content = dedent("""
            jobs:
              setup:
                steps:
                  - name: Sync Python dependencies
                    if: steps.uv-cache.outputs.cache-hit != 'true'
                    run: task -p build:setup:deps:python
        """)
        (tmp_project_with_lint_configs / ".github" / "workflows" / "ci.yml").write_text(ci_content)

        checker = CIChecker(tmp_project_with_lint_configs)
        checker.check()

        assert not checker.violations

    def test_cache_hit_condition_is_rejected_outside_setup_job(self, tmp_project_with_lint_configs: Path) -> None:
        """Job ownership, not shell-text inference, protects correctness steps."""
        (tmp_project_with_lint_configs / "Taskfile.yml").write_text("version: '3'\ntasks: {}")
        ci_content = dedent(r"""
            jobs:
              lint:
                steps:
                  - name: Verify repository
                    if: steps.cache.outputs.cache-hit != 'true'
                    run: |
                      task -o group \
                        --output-group-error-only lint
        """)
        (tmp_project_with_lint_configs / ".github" / "workflows" / "ci.yml").write_text(ci_content)

        checker = CIChecker(tmp_project_with_lint_configs)
        checker.check()

        assert "CI step 'Verify repository' uses a cache-hit condition outside the setup job" in checker.violations


class TestCIWorkflowScriptChecks:
    """Tests for CI workflow script path checks."""

    def test_ci_workflow_rejects_root_script_direct_reference(self, tmp_project_with_lint_configs: Path) -> None:
        (tmp_project_with_lint_configs / "Taskfile.yml").write_text("version: '3'\ntasks: {}")
        ci_content = dedent("""
            jobs:
              lint:
                steps:
                  - name: Run root script
                    run: uv run python scripts/check_sample.py
        """)
        (tmp_project_with_lint_configs / ".github" / "workflows" / "ci.yml").write_text(ci_content)

        checker = CIChecker(tmp_project_with_lint_configs)
        checker.check()

        assert (
            "CI workflow script path must use a public entrypoint under scripts/lint/, scripts/generate/, "
            "scripts/audit/, or scripts/tools/: scripts/check_sample.py"
        ) in checker.violations

    def test_ci_workflow_rejects_package_direct_reference(self, tmp_project_with_lint_configs: Path) -> None:
        (tmp_project_with_lint_configs / "Taskfile.yml").write_text("version: '3'\ntasks: {}")
        ci_content = dedent("""
            jobs:
              lint:
                steps:
                  - name: Run package script
                    run: uv run python scripts/packages/shared.py
        """)
        (tmp_project_with_lint_configs / ".github" / "workflows" / "ci.yml").write_text(ci_content)

        checker = CIChecker(tmp_project_with_lint_configs)
        checker.check()

        assert (
            "CI workflow must not reference scripts/packages/shared.py directly; use a public entrypoint "
            "under scripts/lint/, scripts/generate/, scripts/audit/, or scripts/tools/"
        ) in checker.violations

    def test_ci_workflow_rejects_missing_public_script(self, tmp_project_with_lint_configs: Path) -> None:
        (tmp_project_with_lint_configs / "Taskfile.yml").write_text("version: '3'\ntasks: {}")
        ci_content = dedent("""
            jobs:
              lint:
                steps:
                  - name: Run missing script
                    run: uv run python scripts/audit/octocov/missing.py
        """)
        (tmp_project_with_lint_configs / ".github" / "workflows" / "ci.yml").write_text(ci_content)

        checker = CIChecker(tmp_project_with_lint_configs)
        checker.check()

        assert "CI workflow references missing script scripts/audit/octocov/missing.py" in checker.violations

    def test_ci_workflow_accepts_existing_public_shell_script(self, tmp_project_with_lint_configs: Path) -> None:
        (tmp_project_with_lint_configs / "Taskfile.yml").write_text("version: '3'\ntasks: {}")
        script_path = tmp_project_with_lint_configs / "scripts" / "tools" / "github" / "setup_github-labels.sh"
        script_path.parent.mkdir(parents=True)
        script_path.write_text("#!/usr/bin/env bash\n", encoding="utf-8")
        ci_content = dedent("""
            jobs:
              lint:
                steps:
                  - name: Run public shell script
                    run: sh scripts/tools/github/setup_github-labels.sh
        """)
        (tmp_project_with_lint_configs / ".github" / "workflows" / "ci.yml").write_text(ci_content)

        checker = CIChecker(tmp_project_with_lint_configs)
        checker.check()

        assert not any("setup_github-labels.sh" in violation for violation in checker.violations)
