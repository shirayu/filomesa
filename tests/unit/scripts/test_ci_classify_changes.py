"""Contract tests for scripts/tools/github/ci_classify_changes.py."""

import pytest

from scripts.tools.github.ci_classify_changes import has_code_changes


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
