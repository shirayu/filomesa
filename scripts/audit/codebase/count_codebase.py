#!/usr/bin/env -S uv run python
"""Count lines of code in the codebase by category."""

import argparse
from collections.abc import Callable
from pathlib import Path

from rich.console import Console
from rich.table import Table

from scripts.audit.codebase.metrics import (
    branch_coverage_for_directory,
    branch_coverage_rate,
    count_junit_tests_for_prefix,
    coverage_for_directory,
    coverage_rate,
    format_coverage,
    parse_coverage_report,
    parse_junit_report,
)


def count_lines(root: Path, predicate: Callable[[Path], bool]) -> int:
    """Count total lines in files matching the predicate."""
    total = 0
    for file_path in root.rglob("*"):
        if file_path.is_file() and predicate(file_path):
            try:
                total += sum(1 for _ in file_path.open("r", encoding="utf-8"))
            except UnicodeDecodeError, PermissionError:
                # Skip binary files or files with permission issues
                pass
    return total


def parse_args() -> argparse.Namespace:
    """Parse CLI arguments."""
    parser = argparse.ArgumentParser(description="Count codebase lines with optional coverage metrics.")
    parser.add_argument(
        "--section",
        choices=("backend", "scripts-python", "scripts-ts", "scripts-shell", "frontend"),
        help="Render only one report section; omit to render the full report",
    )
    parser.add_argument("--backend-dir", type=Path, required=True, help="Directory containing backend Python source")
    parser.add_argument("--tests-dir", type=Path, required=True, help="Directory containing backend tests")
    parser.add_argument("--scripts-dir", type=Path, required=True, help="Directory containing scripts")
    parser.add_argument("--frontend-dir", type=Path, required=True, help="Directory containing frontend source")
    parser.add_argument("--backend-coverage", type=Path, help="Coverage XML for backend code")
    parser.add_argument("--scripts-python-coverage", type=Path, help="Coverage XML for Python scripts")
    parser.add_argument("--scripts-ts-coverage", type=Path, help="Coverage XML for TypeScript/JavaScript scripts")
    parser.add_argument("--frontend-coverage", type=Path, help="Coverage XML for the frontend")
    parser.add_argument("--backend-junit", type=Path, help="JUnit XML for backend tests")
    parser.add_argument("--scripts-python-junit", type=Path, help="JUnit XML for Python script tests")
    parser.add_argument("--scripts-ts-junit", type=Path, help="JUnit XML for TypeScript script tests")
    parser.add_argument("--frontend-junit", type=Path, help="JUnit XML for frontend tests")
    return parser.parse_args()


def resolve_path(path: Path, base: Path) -> Path:
    """Resolve a required path relative to the repository root."""
    if path.is_absolute():
        return path
    return (base / path).resolve()


def resolve_optional_path(path: Path | None, base: Path) -> Path | None:
    """Resolve optional paths relative to the repository root."""
    if path is None:
        return None
    return resolve_path(path, base)


def _build_backend_table(
    args: argparse.Namespace,
    repo_root: Path,
    python_dir: Path,
    tests_dir: Path,
) -> Table:
    backend_coverage_stats = parse_coverage_report(resolve_optional_path(args.backend_coverage, repo_root), repo_root)
    backend_junit = parse_junit_report(resolve_optional_path(args.backend_junit, repo_root))

    table = Table(title="Python Backend", show_header=True, header_style="bold magenta")
    table.add_column("Category", style="cyan", width=24)
    table.add_column("Lines", justify="right", style="green")
    table.add_column("Tests", justify="right", style="magenta")
    table.add_column("Line Cov", justify="left", style="blue", no_wrap=True)
    table.add_column("Branch Cov", justify="left", style="yellow", no_wrap=True)

    count = count_lines(python_dir, lambda p: p.suffix == ".py")
    table.add_row(
        "Total (*.py)",
        f"{count:,}",
        f"{backend_junit:,}" if backend_junit is not None else "-",
        format_coverage(coverage_rate(backend_coverage_stats)),
        format_coverage(branch_coverage_rate(backend_coverage_stats)),
    )

    for layer in ["domain", "infrastructure", "usecase", "presentation"]:
        layer_dir = python_dir / layer
        count = count_lines(layer_dir, lambda p: p.suffix == ".py") if layer_dir.exists() else 0
        layer_tests = count_junit_tests_for_prefix(
            resolve_optional_path(args.backend_junit, repo_root), f"tests.unit.{layer}."
        )
        table.add_row(
            f"  {layer.capitalize()}",
            f"{count:,}",
            f"{layer_tests:,}" if layer_tests is not None else "-",
            format_coverage(coverage_for_directory(backend_coverage_stats, layer_dir)),
            format_coverage(branch_coverage_for_directory(backend_coverage_stats, layer_dir)),
        )

    count = count_lines(tests_dir, lambda p: p.suffix == ".py" and "tests/unit/scripts/" not in str(p))
    table.add_row(
        "Backend Test (*.py)",
        f"{count:,}",
        "-",
        format_coverage(coverage_for_directory(backend_coverage_stats, tests_dir)),
        "-",
        style="yellow",
    )
    return table


def _build_scripts_python_table(
    args: argparse.Namespace,
    repo_root: Path,
    scripts_dir: Path,
    tests_dir: Path,
) -> Table:
    scripts_python_coverage_stats = parse_coverage_report(
        resolve_optional_path(args.scripts_python_coverage, repo_root), repo_root
    )
    scripts_python_junit = parse_junit_report(resolve_optional_path(args.scripts_python_junit, repo_root))

    table = Table(title="Scripts (Python)", show_header=True, header_style="bold magenta")
    table.add_column("Category", style="cyan", width=24)
    table.add_column("Lines", justify="right", style="green")
    table.add_column("Tests", justify="right", style="magenta")
    table.add_column("Line Cov", justify="left", style="blue", no_wrap=True)
    table.add_column("Branch Cov", justify="left", style="yellow", no_wrap=True)

    table.add_row(
        "Total (*.py)",
        f"{count_lines(scripts_dir, lambda p: p.suffix == '.py'):,}",
        f"{scripts_python_junit:,}" if scripts_python_junit is not None else "-",
        format_coverage(coverage_rate(scripts_python_coverage_stats)),
        format_coverage(branch_coverage_rate(scripts_python_coverage_stats)),
    )

    script_test_dir = tests_dir / "unit" / "scripts"
    python_script_test_count = (
        count_lines(script_test_dir, lambda p: p.suffix == ".py") if script_test_dir.exists() else 0
    )
    table.add_row("Tests (*.py)", f"{python_script_test_count:,}", "-", "-", "-", style="yellow")
    return table


def _build_scripts_js_ts_table(
    args: argparse.Namespace,
    repo_root: Path,
    scripts_dir: Path,
) -> Table:
    scripts_ts_coverage_stats = parse_coverage_report(
        resolve_optional_path(args.scripts_ts_coverage, repo_root), repo_root
    )
    scripts_ts_junit = parse_junit_report(resolve_optional_path(args.scripts_ts_junit, repo_root))

    table = Table(title="Scripts (JavaScript / TypeScript)", show_header=True, header_style="bold magenta")
    table.add_column("Category", style="cyan", width=24)
    table.add_column("Lines", justify="right", style="green")
    table.add_column("Tests", justify="right", style="magenta")
    table.add_column("Line Cov", justify="left", style="blue", no_wrap=True)
    table.add_column("Branch Cov", justify="left", style="yellow", no_wrap=True)

    js_ts_suffixes = {".js", ".ts"}
    js_ts_prod_count = count_lines(
        scripts_dir,
        lambda p: p.suffix in js_ts_suffixes and not p.name.endswith(".test.ts") and not p.name.endswith(".test.js"),
    )
    table.add_row(
        "Total (*.js, *.ts excl. tests)",
        f"{js_ts_prod_count:,}",
        f"{scripts_ts_junit:,}" if scripts_ts_junit is not None else "-",
        format_coverage(coverage_rate(scripts_ts_coverage_stats)),
        format_coverage(branch_coverage_rate(scripts_ts_coverage_stats)),
    )

    ts_count = count_lines(
        scripts_dir,
        lambda p: p.suffix == ".ts" and not p.name.endswith(".test.ts") and not p.name.endswith(".test.js"),
    )
    table.add_row("  TypeScript (*.ts)", f"{ts_count:,}", "-", "-", "-")

    js_count = count_lines(
        scripts_dir,
        lambda p: p.suffix == ".js" and not p.name.endswith(".test.ts") and not p.name.endswith(".test.js"),
    )
    table.add_row("  JavaScript (*.js)", f"{js_count:,}", "-", "-", "-")

    test_count = count_lines(scripts_dir, lambda p: p.name.endswith(".test.ts") or p.name.endswith(".test.js"))
    table.add_row("Tests (*.test.ts, *.test.js)", f"{test_count:,}", "-", "-", "-", style="yellow")
    return table


def _build_frontend_table(
    args: argparse.Namespace,
    repo_root: Path,
    frontend_dir: Path,
) -> Table:
    frontend_coverage_stats = parse_coverage_report(resolve_optional_path(args.frontend_coverage, repo_root), repo_root)
    frontend_junit = parse_junit_report(resolve_optional_path(args.frontend_junit, repo_root))
    frontend_junit_path = resolve_optional_path(args.frontend_junit, repo_root)

    table = Table(title="TypeScript Frontend", show_header=True, header_style="bold magenta")
    table.add_column("Category", style="cyan", width=24)
    table.add_column("Lines", justify="right", style="green")
    table.add_column("Tests", justify="right", style="magenta")
    table.add_column("Line Cov", justify="left", style="blue", no_wrap=True)
    table.add_column("Branch Cov", justify="left", style="yellow", no_wrap=True)

    def is_production_source(p: Path) -> bool:
        return (
            p.suffix in {".ts", ".tsx"}
            and not p.name.endswith(".gen.ts")
            and not p.name.endswith(".test.ts")
            and not p.name.endswith(".test.tsx")
            and "test-utils" not in p.parts
        )

    prod_count = count_lines(frontend_dir, is_production_source)
    table.add_row(
        "Production (*.ts, *.tsx, excl. generated)",
        f"{prod_count:,}",
        f"{frontend_junit:,}" if frontend_junit is not None else "-",
        format_coverage(coverage_rate(frontend_coverage_stats)),
        format_coverage(branch_coverage_rate(frontend_coverage_stats)),
    )

    features_dir = frontend_dir / "src" / "features"
    if features_dir.exists():
        for feature in sorted(f.name for f in features_dir.iterdir() if f.is_dir()):
            feature_dir = features_dir / feature
            feature_count = count_lines(feature_dir, is_production_source)
            table.add_row(
                f"  {feature}",
                f"{feature_count:,}",
                f"{count_junit_tests_for_prefix(frontend_junit_path, f'frontend/src/features/{feature}/'):,}"
                if count_junit_tests_for_prefix(frontend_junit_path, f"frontend/src/features/{feature}/") is not None
                else "-",
                format_coverage(coverage_for_directory(frontend_coverage_stats, feature_dir)),
                format_coverage(branch_coverage_for_directory(frontend_coverage_stats, feature_dir)),
            )

    gen_count = count_lines(frontend_dir, lambda p: p.name.endswith(".gen.ts"))
    table.add_row("Generated (*.gen.ts)", f"{gen_count:,}", "-", "-", "-", style="dim")

    test_count = count_lines(frontend_dir, lambda p: p.name.endswith(".test.ts") or p.name.endswith(".test.tsx"))
    table.add_row("Tests (*.test.ts, *.test.tsx)", f"{test_count:,}", "-", "-", "-", style="yellow")

    utils_count = count_lines(
        frontend_dir,
        lambda p: (
            "test-utils" in p.parts
            and (p.suffix == ".ts" or p.suffix == ".tsx")
            and not p.name.endswith(".test.ts")
            and not p.name.endswith(".test.tsx")
        ),
    )
    table.add_row("Test Utilities", f"{utils_count:,}", "-", "-", "-", style="yellow")
    return table


def main() -> None:
    """Run the codebase line count analysis."""
    args = parse_args()
    console = Console()
    repo_root = Path(__file__).parent.parent
    python_dir = resolve_path(args.backend_dir, repo_root)
    tests_dir = resolve_path(args.tests_dir, repo_root)
    scripts_dir = resolve_path(args.scripts_dir, repo_root)
    frontend_dir = resolve_path(args.frontend_dir, repo_root)
    section = getattr(args, "section", None)
    console.print("\n[bold cyan]Codebase Line Count Analysis[/bold cyan]\n")

    if section in (None, "backend"):
        console.print(_build_backend_table(args, repo_root, python_dir, tests_dir))
        console.print()
    if section in (None, "scripts-python"):
        console.print(_build_scripts_python_table(args, repo_root, scripts_dir, tests_dir))
        console.print()
    if section in (None, "scripts-ts"):
        console.print(_build_scripts_js_ts_table(args, repo_root, scripts_dir))
        console.print()
    if section in (None, "scripts-shell"):
        shell_count = count_lines(scripts_dir, lambda p: p.suffix == ".sh")
        if shell_count:
            scripts_shell_table = Table(title="Scripts (Shell)", show_header=True, header_style="bold magenta")
            scripts_shell_table.add_column("Category", style="cyan", width=40)
            scripts_shell_table.add_column("Lines", justify="right", style="green")
            scripts_shell_table.add_row("Shell (*.sh)", f"{shell_count:,}")
            console.print(scripts_shell_table)
            console.print()
    if section in (None, "frontend"):
        console.print(_build_frontend_table(args, repo_root, frontend_dir))
        console.print()


if __name__ == "__main__":  # pragma: no cover
    main()
