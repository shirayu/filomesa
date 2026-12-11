"""Tests for scripts.check_line_counts."""

import argparse
from pathlib import Path

import pytest
from rich.console import Console

from filomesa.infrastructure.console import rich_console
from scripts.lint.py.style import check_line_counts


@pytest.fixture(autouse=True)
def deterministic_console(monkeypatch: pytest.MonkeyPatch) -> None:
    """Force the shared rich console to plain output for this module's assertions.

    ``rich_console.console`` is a process-wide singleton constructed once at
    import time; its color/terminal detection is snapshotted from whatever
    environment happened to be active then (for example a color-capable
    ``TERM``/``COLORTERM`` in an interactive shell), independent of whether the
    current test's stdout is captured. Without this, table output can carry
    ANSI escape codes that break plain-substring assertions on `captured.out`.
    """
    monkeypatch.setattr(rich_console, "console", Console(no_color=True, force_terminal=False))


@pytest.fixture()
def repo_root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Provide a temporary repository root and patch the module constant."""
    root = tmp_path / "repo"
    root.mkdir()
    monkeypatch.setattr(check_line_counts, "REPO_ROOT", root)
    return root


def _write_lines(repo_root: Path, relative_path: str, line_count: int) -> Path:
    file_path = repo_root / relative_path
    file_path.parent.mkdir(parents=True, exist_ok=True)
    file_path.write_text("\n".join(str(index) for index in range(line_count)), encoding="utf-8")
    return file_path


def _build_args(**overrides: object) -> argparse.Namespace:
    return argparse.Namespace(
        paths=overrides.get("paths", [Path(".")]),
        info=overrides.get("info"),
        warning=overrides.get("warning"),
        error=overrides.get("error"),
        exclude_pattern=overrides.get("exclude_pattern", []),
        include_pattern=overrides.get("include_pattern"),
        config=overrides.get("config"),
        profile=overrides.get("profile"),
    )


class TestIterFilesForTarget:
    def test_filters_directory_entries_with_patterns(self, repo_root: Path) -> None:
        (repo_root / "src").mkdir()
        _write_lines(repo_root, "src/keep.py", 3)
        _write_lines(repo_root, "src/skip_this.py", 3)
        _write_lines(repo_root, "src/keep.txt", 3)

        files = list(
            check_line_counts._iter_files_for_target(
                Path("src"),
                exclude_patterns=["*skip*.py", "*.txt"],
                include_patterns=["*.py"],
            ),
        )

        relative_paths = sorted(path.relative_to(repo_root).as_posix() for path in files)
        assert relative_paths == ["src/keep.py"]

    def test_handles_file_targets_and_exclusions(self, repo_root: Path) -> None:
        target = _write_lines(repo_root, "single.py", 2)

        included = list(
            check_line_counts._iter_files_for_target(
                Path("single.py"),
                exclude_patterns=[],
                include_patterns=["*.py"],
            ),
        )
        assert included == [target]

        excluded = list(
            check_line_counts._iter_files_for_target(
                Path("single.py"),
                exclude_patterns=["single.py"],
                include_patterns=["*.py"],
            ),
        )
        assert excluded == []

    def test_raises_for_missing_targets(self, repo_root: Path) -> None:
        missing_relative = (repo_root / "does_not_exist").relative_to(repo_root)
        with pytest.raises(FileNotFoundError):
            list(
                check_line_counts._iter_files_for_target(
                    missing_relative,
                    exclude_patterns=[],
                    include_patterns=None,
                ),
            )


class TestClassifyResults:
    def test_error_threshold_classification(self, repo_root: Path) -> None:
        f = _write_lines(repo_root, "big.py", 100)
        infos, warnings, errors = check_line_counts.classify_results([f], 10, 50, 80)
        assert len(errors) == 1
        assert warnings == []
        assert infos == []

    def test_warning_threshold_classification(self, repo_root: Path) -> None:
        f = _write_lines(repo_root, "medium.py", 60)
        infos, warnings, errors = check_line_counts.classify_results([f], 10, 50, 80)
        assert len(warnings) == 1
        assert errors == []
        assert infos == []

    def test_info_threshold_classification(self, repo_root: Path) -> None:
        f = _write_lines(repo_root, "small.py", 15)
        infos, warnings, errors = check_line_counts.classify_results([f], 10, 50, 80)
        assert len(infos) == 1
        assert warnings == []
        assert errors == []

    def test_below_all_thresholds(self, repo_root: Path) -> None:
        f = _write_lines(repo_root, "tiny.py", 5)
        infos, warnings, errors = check_line_counts.classify_results([f], 10, 50, 80)
        assert infos == []
        assert warnings == []
        assert errors == []

    def test_no_thresholds_skips_all(self, repo_root: Path) -> None:
        f = _write_lines(repo_root, "any.py", 200)
        infos, warnings, errors = check_line_counts.classify_results([f], None, None, None)
        assert infos == []
        assert warnings == []
        assert errors == []


class TestCountLines:
    def test_counts_plain_markdown_physical_lines(self, repo_root: Path) -> None:
        path = repo_root / "plain.md"
        path.write_text("# Heading\n\nBody\n", encoding="utf-8")

        assert check_line_counts.count_lines(path) == 3

    def test_excludes_single_and_multiline_html_comments(self, repo_root: Path) -> None:
        path = repo_root / "comments.md"
        path.write_text(
            "# Heading\n<!-- one line -->\n<!--\nhidden\n-->\nBody\n",
            encoding="utf-8",
        )

        assert check_line_counts.count_lines(path) == 2

    def test_counts_lines_with_visible_content_around_comments(self, repo_root: Path) -> None:
        path = repo_root / "mixed.md"
        path.write_text("Before <!-- hidden --> after\n<!-- hidden --> visible\n\n", encoding="utf-8")

        assert check_line_counts.count_lines(path) == 3

    def test_counts_html_comment_examples_inside_fenced_code(self, repo_root: Path) -> None:
        path = repo_root / "example.md"
        path.write_text(
            "```html\n<!-- implementation-symbols\nhidden-looking example\n-->\n```\n",
            encoding="utf-8",
        )

        assert check_line_counts.count_lines(path) == 5

    def test_rejects_unclosed_html_comments(self, repo_root: Path) -> None:
        path = repo_root / "unclosed.md"
        path.write_text("# Heading\n<!-- unclosed\nhidden\n", encoding="utf-8")

        with pytest.raises(check_line_counts.UnclosedMarkdownCommentError):
            check_line_counts.count_lines(path)

    def test_keeps_non_markdown_counting_unchanged(self, repo_root: Path) -> None:
        path = repo_root / "source.ts"
        path.write_text("<!--\nnot an HTML document comment\n-->\n", encoding="utf-8")

        assert check_line_counts.count_lines(path) == 3

    def test_non_markdown_uses_physical_newlines_only(self, repo_root: Path) -> None:
        path = repo_root / "binary.pyc"
        path.write_bytes(b"first\x85second\nthird")

        assert check_line_counts.count_lines(path) == 2

    def test_classification_uses_visible_markdown_lines(self, repo_root: Path) -> None:
        path = repo_root / "manifest.md"
        path.write_text("<!--\nmetadata\n-->\n# Heading\nBody\n", encoding="utf-8")

        infos, warnings, errors = check_line_counts.classify_results([path], None, None, 3)

        assert infos == []
        assert warnings == []
        assert errors == []


class TestMainFlow:
    def test_config_profile_flow_applies_profile_patterns(
        self,
        repo_root: Path,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        _write_lines(repo_root, "docs/keep.md", 12)
        _write_lines(repo_root, "docs/ignored.md", 100)
        _write_lines(repo_root, "docs/ignored.txt", 100)
        config_path = repo_root / "config" / "lint" / "line-counts.json"
        config_path.parent.mkdir(parents=True)
        config_path.write_text(
            """
            {
              "profiles": {
                "docs": {
                  "paths": ["docs"],
                  "error": 20,
                  "info": 10,
                  "include_patterns": ["*.md"],
                  "exclude_patterns": ["docs/ignored.md"]
                }
              }
            }
            """,
            encoding="utf-8",
        )

        args = _build_args(config=Path("config/lint/line-counts.json"), profile="docs")
        monkeypatch.setattr(check_line_counts, "parse_args", lambda: args)

        check_line_counts.main()

        captured = capsys.readouterr()
        assert "docs/keep.md" in captured.out
        assert "docs/ignored.md" not in captured.out
        assert "docs/ignored.txt" not in captured.out

    def test_config_profile_requires_config_and_profile(
        self,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        args = _build_args(config=Path("config/lint/line-counts.json"), profile=None)
        monkeypatch.setattr(check_line_counts, "parse_args", lambda: args)

        with pytest.raises(SystemExit) as exc_info:
            check_line_counts.main()

        assert exc_info.value.code == "--config and --profile must be provided together."

    def test_warning_flow_prints_table_and_returns_success(
        self,
        repo_root: Path,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        _write_lines(repo_root, "components/info_component.tsx", 12)
        _write_lines(repo_root, "components/warning_component.tsx", 26)

        args = _build_args(info=10, warning=20, error=40)
        monkeypatch.setattr(check_line_counts, "parse_args", lambda: args)

        check_line_counts.main()

        captured = capsys.readouterr()
        assert "components/info_component.tsx" in captured.out
        assert "components/warning_component.tsx" in captured.out
        assert "warning file(s) exceeding the threshold (20 lines)" in captured.out
        assert captured.err == ""

    def test_error_flow_exits_with_status_and_mentions_error(
        self,
        repo_root: Path,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        _write_lines(repo_root, "components/error_component.tsx", 45)

        args = _build_args(info=10, warning=20, error=30)
        monkeypatch.setattr(check_line_counts, "parse_args", lambda: args)

        with pytest.raises(SystemExit) as exc_info:
            check_line_counts.main()

        assert exc_info.value.code == 1
        captured = capsys.readouterr()
        normalized_output = " ".join(captured.out.split())
        assert "components/error_component.tsx" in captured.out
        assert "Line count errors detected. Consider splitting large files by responsibility." in normalized_output
        assert captured.err == ""

    def test_info_only_flow(
        self,
        repo_root: Path,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        _write_lines(repo_root, "components/info_only.tsx", 15)

        args = _build_args(info=10, warning=50, error=100)
        monkeypatch.setattr(check_line_counts, "parse_args", lambda: args)

        check_line_counts.main()

        captured = capsys.readouterr()
        assert "components/info_only.tsx" in captured.out
        assert "info file(s) exceeding the threshold (10 lines)" in captured.out

    def test_all_within_limits_flow(
        self,
        repo_root: Path,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        _write_lines(repo_root, "components/small.tsx", 3)

        args = _build_args(info=10, warning=50, error=100)
        monkeypatch.setattr(check_line_counts, "parse_args", lambda: args)

        check_line_counts.main()

        captured = capsys.readouterr()
        assert "within the configured limits" in captured.out
