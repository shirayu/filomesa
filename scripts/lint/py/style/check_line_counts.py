from __future__ import annotations

import argparse
import fnmatch
import json
import re
from collections.abc import Iterable, Sequence
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field
from rich.table import Table

from filomesa.infrastructure.console import rich_console


def _repo_root() -> Path:
    path = Path(__file__).resolve()
    scripts_index = path.parts.index("scripts")
    return Path(*path.parts[:scripts_index])


REPO_ROOT = _repo_root()
DEFAULT_EXCLUDES = ["*gen.ts"]
# regex: justified - detects a Markdown code fence opener/closer, allowing up to 3 leading spaces
MARKDOWN_FENCE_PATTERN = re.compile(r"^[ \t]{0,3}(`{3,}|~{3,})")


class UnclosedMarkdownCommentError(ValueError):
    """Raised when a Markdown HTML comment has no closing marker."""


class LineCountResult(BaseModel):
    """Line count summary for a file."""

    model_config = ConfigDict(frozen=True)

    path: Path
    line_count: int


class LineCountProfile(BaseModel):
    """Configurable line-count check profile."""

    model_config = ConfigDict(frozen=True)

    paths: tuple[Path, ...]
    info: int | None = None
    warning: int | None = None
    error: int | None = None
    include_patterns: tuple[str, ...] | None = Field(default=None, alias="include_patterns")
    exclude_patterns: tuple[str, ...] = Field(default_factory=tuple, alias="exclude_patterns")


class LineCountConfig(BaseModel):
    """Line-count check configuration file."""

    model_config = ConfigDict(frozen=True)

    profiles: dict[str, LineCountProfile]


class LineCountOptions(BaseModel):
    """Resolved line-count check options."""

    model_config = ConfigDict(frozen=True)

    paths: tuple[Path, ...]
    info: int | None
    warning: int | None
    error: int | None
    exclude_patterns: tuple[str, ...]
    include_patterns: tuple[str, ...] | None


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Check file line counts and report warnings/errors once thresholds are exceeded.",
    )
    parser.add_argument(
        "--paths",
        nargs="+",
        type=Path,
        default=[Path("frontend")],
        help="Target paths to scan (relative to repository root).",
    )
    parser.add_argument(
        "--info",
        type=int,
        default=None,
        help="Emit info messages for files whose line count is greater than or equal to this value (omit to disable).",
    )
    parser.add_argument(
        "--warning",
        type=int,
        default=None,
        help="Emit warnings for files whose line count is greater than or equal to this value (omit to disable).",
    )
    parser.add_argument(
        "--error",
        type=int,
        default=None,
        help="Emit errors for files whose line count is greater than or equal to this value (omit to disable).",
    )
    parser.add_argument(
        "--exclude-pattern",
        action="append",
        default=list(DEFAULT_EXCLUDES),
        help="Glob pattern to exclude (may be provided multiple times). Matches are evaluated against relative paths.",
    )
    parser.add_argument(
        "--include-pattern",
        action="append",
        default=None,
        help="Glob pattern to include (may be provided multiple times). If provided, only matching files are scanned.",
    )
    parser.add_argument(
        "--config",
        type=Path,
        default=None,
        help="Optional JSON config path containing named line-count profiles.",
    )
    parser.add_argument(
        "--profile",
        default=None,
        help="Profile name to load from --config.",
    )
    return parser.parse_args()


def load_config(config_path: Path) -> LineCountConfig:
    with (REPO_ROOT / config_path).open("r", encoding="utf-8") as config_file:
        return LineCountConfig.model_validate(json.load(config_file))


def resolve_options(args: argparse.Namespace) -> LineCountOptions:
    if args.config or args.profile:
        if not args.config or not args.profile:
            raise SystemExit("--config and --profile must be provided together.")
        config = load_config(args.config)
        try:
            profile = config.profiles[args.profile]
        except KeyError as error:
            raise SystemExit(f"Unknown line-count profile: {args.profile}") from error
        return LineCountOptions(
            paths=profile.paths,
            info=profile.info,
            warning=profile.warning,
            error=profile.error,
            exclude_patterns=tuple(DEFAULT_EXCLUDES) + profile.exclude_patterns,
            include_patterns=profile.include_patterns,
        )

    return LineCountOptions(
        paths=tuple(args.paths),
        info=args.info,
        warning=args.warning,
        error=args.error,
        exclude_patterns=tuple(args.exclude_pattern),
        include_patterns=tuple(args.include_pattern) if args.include_pattern else None,
    )


def gather_files(
    target_paths: Sequence[Path],
    exclude_patterns: Sequence[str],
    include_patterns: Sequence[str] | None,
) -> Iterable[Path]:
    for target in target_paths:
        yield from _iter_files_for_target(target, exclude_patterns, include_patterns)


def _iter_files_for_target(
    target: Path, exclude_patterns: Sequence[str], include_patterns: Sequence[str] | None
) -> Iterable[Path]:
    absolute = (REPO_ROOT / target).resolve()
    if not absolute.exists():
        raise FileNotFoundError(f"Target path does not exist: {absolute}")
    if absolute.is_file():
        if _is_included_file(absolute, exclude_patterns, include_patterns):
            yield absolute
        return
    for file_path in absolute.rglob("*"):
        if file_path.is_file() and _is_included_file(file_path, exclude_patterns, include_patterns):
            yield file_path


def is_excluded(relative_path: Path, patterns: Sequence[str]) -> bool:
    if not patterns:
        return False
    path_str = relative_path.as_posix()
    filename = relative_path.name
    return any(fnmatch.fnmatch(path_str, pattern) or fnmatch.fnmatch(filename, pattern) for pattern in patterns)


def is_included(relative_path: Path, patterns: Sequence[str] | None) -> bool:
    if not patterns:
        return True
    path_str = relative_path.as_posix()
    filename = relative_path.name
    return any(fnmatch.fnmatch(path_str, pattern) or fnmatch.fnmatch(filename, pattern) for pattern in patterns)


def _is_included_file(file_path: Path, exclude_patterns: Sequence[str], include_patterns: Sequence[str] | None) -> bool:
    relative = file_path.relative_to(REPO_ROOT)
    return is_included(relative, include_patterns) and not is_excluded(relative, exclude_patterns)


def _visible_markdown_line_count(lines: list[str], file_path: Path) -> int:
    count = 0
    in_comment = False
    fence_character: str | None = None
    for line in lines:
        if fence_character is not None:
            count += 1
            fence_match = MARKDOWN_FENCE_PATTERN.match(line)
            if fence_match and fence_match.group(1)[0] == fence_character:
                fence_character = None
            continue

        cursor = 0
        visible_parts: list[str] = []
        touched_comment = in_comment
        while cursor < len(line):
            if in_comment:
                close = line.find("-->", cursor)
                if close == -1:
                    cursor = len(line)
                    continue
                cursor = close + len("-->")
                in_comment = False
                continue
            opening = line.find("<!--", cursor)
            if opening == -1:
                visible_parts.append(line[cursor:])
                cursor = len(line)
                continue
            visible_parts.append(line[cursor:opening])
            cursor = opening + len("<!--")
            in_comment = True
            touched_comment = True

        visible = "".join(visible_parts)
        fence_match = MARKDOWN_FENCE_PATTERN.match(visible)
        if fence_match:
            fence_character = fence_match.group(1)[0]
        if not touched_comment or visible.strip():
            count += 1

    if in_comment:
        raise UnclosedMarkdownCommentError(f"Unclosed HTML comment in Markdown file: {file_path}")
    return count


def count_lines(file_path: Path) -> int:
    if file_path.suffix != ".md":
        with file_path.open("r", encoding="utf-8", errors="ignore") as file_handle:
            return sum(1 for _ in file_handle)
    with file_path.open("r", encoding="utf-8", errors="ignore") as file_handle:
        lines = file_handle.read().splitlines()
    return _visible_markdown_line_count(lines, file_path)


def classify_results(
    paths: Iterable[Path],
    info_threshold: int | None,
    warn_threshold: int | None,
    error_threshold: int | None,
) -> tuple[list[LineCountResult], list[LineCountResult], list[LineCountResult]]:
    infos: list[LineCountResult] = []
    warnings: list[LineCountResult] = []
    errors: list[LineCountResult] = []
    for file_path in paths:
        line_count = count_lines(file_path)
        result = LineCountResult(path=file_path.relative_to(REPO_ROOT), line_count=line_count)
        if error_threshold and line_count >= error_threshold:
            errors.append(result)
        elif warn_threshold and line_count >= warn_threshold:
            warnings.append(result)
        elif info_threshold and line_count >= info_threshold:
            infos.append(result)
    return infos, warnings, errors


def render_table(
    infos: Sequence[LineCountResult],
    warnings: Sequence[LineCountResult],
    errors: Sequence[LineCountResult],
) -> None:
    rows: list[tuple[str, LineCountResult]] = (
        [("info", entry) for entry in infos]
        + [("warning", entry) for entry in warnings]
        + [("error", entry) for entry in errors]
    )

    if not rows:
        return

    table = Table(title="Line Count Report", title_style="bold cyan")
    table.add_column("Level", justify="left", style="bold")
    table.add_column("Lines", justify="right")
    table.add_column("Path", justify="left")

    style_map = {"info": "cyan", "warning": "yellow", "error": "red"}

    for severity, result in sorted(rows, key=lambda item: (item[0], item[1].line_count)):
        table.add_row(
            severity.title(),
            str(result.line_count),
            result.path.as_posix(),
            style=style_map.get(severity, "white"),
        )

    rich_console.console.print(table)


def run_check(
    options: LineCountOptions,
) -> tuple[list[LineCountResult], list[LineCountResult], list[LineCountResult]]:
    info_threshold = options.info if options.info and options.info > 0 else None
    warn_threshold = options.warning if options.warning and options.warning > 0 else None
    error_threshold = options.error if options.error and options.error > 0 else None

    files = list(gather_files(options.paths, options.exclude_patterns, options.include_patterns))
    return classify_results(files, info_threshold, warn_threshold, error_threshold)


def main() -> None:
    args = parse_args()
    options = resolve_options(args)
    info_threshold = options.info if options.info and options.info > 0 else None
    warn_threshold = options.warning if options.warning and options.warning > 0 else None
    infos, warnings, errors = run_check(options)

    render_table(infos, warnings, errors)

    if errors:
        rich_console.print_error("Line count errors detected. Consider splitting large files by responsibility.")
        raise SystemExit(1)
    if warnings:
        rich_console.print_warning(
            f"Found {len(warnings)} warning file(s) exceeding the threshold ({warn_threshold} lines).",
        )
    elif infos:
        rich_console.console.print(
            f"[cyan]Found {len(infos)} info file(s) exceeding the threshold ({info_threshold} lines).[/cyan]",
        )
    else:
        rich_console.print_success("All scanned files are within the configured limits.")


if __name__ == "__main__":
    main()
