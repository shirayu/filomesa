"""Command-line interface for architecture checker."""

import argparse
import io
import logging
import os
import sys
import time
from pathlib import Path

from rich.console import Console
from rich.logging import RichHandler

from scripts.packages.architecture_checker.checker_facade import ArchitectureDependencyChecker
from scripts.packages.architecture_checker.cli_config import (
    load_aggregate_config,
    load_raise_config,
    validate_backend_directory,
)


def create_argument_parser() -> argparse.ArgumentParser:
    """Create and configure argument parser."""
    parser = argparse.ArgumentParser(
        description="Check Clean Architecture dependency rules for backend code",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Clean Architecture dependency rules:
- Domain layer: Cannot import from any other layers
- UseCase layer: Can only import from domain layer
- Infrastructure layer: Can only import from domain layer
- Presentation layer: Can import from domain, usecase, and infrastructure layers

Examples:
  %(prog)s ./filomesa filomesa  # Use default directory names
  %(prog)s ./src myapp --domain core --usecase usecases --infrastructure infra --presentation api
  %(prog)s ./backend myapp --domain domain --usecase usecase --infrastructure infra --presentation web --application app
  %(prog)s ./filomesa filomesa --tests ./tests  # Check tests directory too
  %(prog)s -v ./filomesa filomesa  # verbose logging
        """,
    )

    parser.add_argument(
        "backend_path",
        type=Path,
        help="Path to the backend directory (e.g., ./filomesa, ./src)",
    )

    parser.add_argument(
        "package_name",
        type=str,
        help="Package name to check for internal imports (e.g., filomesa, myapp)",
    )

    parser.add_argument(
        "--domain",
        type=str,
        default="domain",
        help="Domain layer directory name (default: domain)",
    )

    parser.add_argument(
        "--usecase",
        type=str,
        default="usecase",
        help="UseCase layer directory name (default: usecase)",
    )

    parser.add_argument(
        "--infrastructure",
        type=str,
        default="infrastructure",
        help="Infrastructure layer directory name (default: infrastructure)",
    )

    parser.add_argument(
        "--presentation",
        type=str,
        default="presentation",
        help="Presentation layer directory name (default: presentation)",
    )

    parser.add_argument(
        "--application",
        type=str,
        help="Application layer directory name (optional)",
    )

    parser.add_argument(
        "--tests",
        type=Path,
        help="Tests directory path to check (optional, e.g., ./tests)",
    )

    parser.add_argument(
        "--anemic-threshold",
        type=int,
        default=1,
        help="Threshold for anemic domain model detection (default: 1). "
        "Entities with business methods <= this value are considered anemic.",
    )

    parser.add_argument(
        "--aggregate-config",
        type=Path,
        help="Path to aggregate configuration JSON file (e.g., config/backend/aggregates.json)",
    )

    parser.add_argument(
        "--raise-config",
        type=Path,
        help="Path to raise checker configuration JSON file (e.g., config/backend/raise.json)",
    )

    parser.add_argument(
        "--check-interface-segregation",
        action="store_true",
        help="Check for Interface Segregation Principle violations",
    )

    parser.add_argument(
        "--isp-threshold",
        type=float,
        default=30.0,
        help="Threshold for interface segregation check (default: 30.0). "
        "UseCases using fewer than this percentage of interface methods will be flagged.",
    )

    parser.add_argument(
        "--isp-exclude",
        nargs="*",
        default=[],
        help="List of interface names to exclude from ISP checks (e.g., UnitOfWorkInterface). "
        "These interfaces will still appear in the statistics table but marked as excluded.",
    )

    parser.add_argument(
        "-v",
        "--verbose",
        action="store_true",
        help="Enable verbose logging",
    )

    return parser


def setup_logging(verbose: bool) -> tuple[Console, logging.Logger]:
    """Setup logging configuration."""
    console = Console(stderr=True)
    log_level = logging.DEBUG if verbose else logging.INFO
    logging.basicConfig(
        level=log_level,
        format="%(message)s",
        datefmt="[%X]",
        handlers=[RichHandler(console=console, rich_tracebacks=True)],
    )
    return console, logging.getLogger(__name__)


def check_main_code(checker: ArchitectureDependencyChecker, logger: logging.Logger) -> None:
    """Check main code for violations."""
    missing_directories = checker.validate_directory_structure()
    if missing_directories:
        logger.error("Required directory structure is missing:")
        for missing_item in missing_directories:
            logger.error(f"  - {missing_item}")
        logger.error("Clean Architecture requires all layer directories and their essential subdirectories to exist.")
        sys.exit(1)

    checker.check_all_files()


def check_test_code(
    checker: ArchitectureDependencyChecker, tests_path: Path, args: argparse.Namespace, logger: logging.Logger
) -> None:
    """Check test code for violations."""
    if not tests_path.exists():
        logger.warning(f"Tests directory does not exist: {tests_path}")
        return

    if not tests_path.is_dir():
        logger.warning(f"Tests path is not a directory: {tests_path}")
        return

    logger.info(f"Checking tests directory: {tests_path}")
    checker.setup_test_config(
        tests_path,
        args.domain,
        args.usecase,
        args.infrastructure,
        args.presentation,
        args.application,
    )

    missing_test_directories = checker.validate_test_directory_structure()
    if missing_test_directories:
        logger.error("Required test directory structure is missing:")
        for missing_item in missing_test_directories:
            logger.error(f"  - {missing_item}")
        logger.error("Test directories should follow the same Clean Architecture structure.")
        sys.exit(1)

    checker.check_all_test_files()


def report_violations(checker: ArchitectureDependencyChecker, logger: logging.Logger) -> int:
    """Report violations and return exit code."""
    # Ensure stdout is in blocking mode to prevent BlockingIOError when piping
    try:
        os.set_blocking(sys.stdout.fileno(), True)
    except AttributeError, io.UnsupportedOperation:
        # stdout doesn't support fileno() (e.g., in tests with StringIO)
        pass
    output = checker.format_violations()
    remaining = output + "\n"
    while remaining:
        try:
            written = sys.stdout.write(remaining)
            sys.stdout.flush()
            if written is None:
                break
            remaining = remaining[written:]
        except BlockingIOError:
            time.sleep(0.01)
        except BrokenPipeError:
            break

    non_excluded_isp_violations = [v for v in checker.isp_violations if not v.is_excluded]

    violation_counts = [
        ("main code dependency", len(checker.violations)),
        ("test code dependency", len(checker.test_violations)),
        ("transaction pattern", len(checker.transaction_violations)),
        ("Unit of Work usage", len(checker.uow_usage_violations)),
        ("anemic domain model", len(checker.anemic_violations)),
        ("aggregate consistency", len(checker.aggregate_violations)),
        ("Unit of Work pattern", len(checker.uow_violations)),
        ("raise exception", len(checker.raise_violations)),
        ("Interface Segregation Principle", len(non_excluded_isp_violations)),
        ("unused repository interface", len(checker.unused_repo_violations)),
    ]

    has_violations = False
    for label, count in violation_counts:
        if count:
            has_violations = True
            logger.error(f"Found {count} {label} violation(s)")

    return 1 if has_violations else 0


def main() -> int:
    """Main function to check Clean Architecture dependencies."""
    parser = create_argument_parser()
    args = parser.parse_args()

    _console, logger = setup_logging(args.verbose)

    backend_path = args.backend_path.resolve()

    logger.debug(f"Backend path: {backend_path}")
    logger.debug(f"Package name: {args.package_name}")
    logger.debug(f"Domain dir: {args.domain}")
    logger.debug(f"UseCase dir: {args.usecase}")
    logger.debug(f"Infrastructure dir: {args.infrastructure}")
    logger.debug(f"Presentation dir: {args.presentation}")
    logger.debug(f"Application dir: {args.application}")
    logger.debug(f"Tests dir: {args.tests}")
    logger.debug(f"Anemic threshold: {args.anemic_threshold}")

    validate_backend_directory(backend_path, logger)

    aggregate_config = load_aggregate_config(args.aggregate_config, logger) if args.aggregate_config else None
    raise_checker_config = load_raise_config(args.raise_config, logger)

    checker = ArchitectureDependencyChecker.create_with_config(
        backend_path,
        args.package_name,
        args.domain,
        args.usecase,
        args.infrastructure,
        args.presentation,
        args.application,
        args.anemic_threshold,
        aggregate_config,
        args.isp_threshold,
        args.check_interface_segregation,
        args.isp_exclude,
        raise_checker_config,
    )

    check_main_code(checker, logger)

    if args.tests:
        tests_path = args.tests.resolve()
        logger.debug(f"Tests path: {tests_path}")
        check_test_code(checker, tests_path, args, logger)

    return report_violations(checker, logger)


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
