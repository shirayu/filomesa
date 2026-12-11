"""Contract tests for scripts/tools/github/ci_classify_changes.py."""

import pytest

from scripts.tools.github.ci_classify_changes import has_code_changes, has_landing_changes


@pytest.mark.parametrize(
    "paths",
    [
        ["docs/README.md"],
        ["docs/backend/testing.md", "landing/index.html"],
        [".github/ISSUE_TEMPLATE/bug.yml", ".github/FUNDING.yml"],
    ],
)
def test_non_code_only_changes_are_not_code(paths: list[str]) -> None:
    assert has_code_changes(paths) is False


@pytest.mark.parametrize(
    "paths",
    [
        ["filomesa/main.py"],
        ["docs/README.md", "frontend/src/App.tsx"],
        ["README.md"],
        ["pnpm-lock.yaml"],
        [".github/workflows/ci.yml"],
        ["containers/prod/compose.yaml"],
        ["docsx/file.md"],
    ],
)
def test_any_other_path_is_code(paths: list[str]) -> None:
    assert has_code_changes(paths) is True


def test_empty_input_fails_safe_to_code() -> None:
    assert has_code_changes([]) is True
    assert has_code_changes(["", "\n"]) is True


@pytest.mark.parametrize(
    "paths",
    [
        ["landing/src/pages/index.astro"],
        ["taskfiles/Taskfile.landing.yml"],
        ["package.json"],
        ["pnpm-lock.yaml"],
        ["docs/README.md", "landing/public/favicon.png"],
    ],
)
def test_landing_build_inputs_are_detected(paths: list[str]) -> None:
    assert has_landing_changes(paths) is True


@pytest.mark.parametrize(
    "paths",
    [
        ["docs/README.md"],
        ["filomesa/main.py"],
        ["frontend/src/App.tsx"],
        ["landingx/file.md"],
        ["pyproject.toml"],
    ],
)
def test_unrelated_paths_do_not_trigger_landing_build(paths: list[str]) -> None:
    assert has_landing_changes(paths) is False


def test_empty_input_fails_safe_to_landing() -> None:
    assert has_landing_changes([]) is True
