"""Path policy for backend semantic type scanning."""

from pathlib import Path

BACKEND_CHECK_DIRECTORIES = ("filomesa", "tests")
BACKEND_CHECK_EXCLUDED_PARTS = frozenset({"__pycache__"})
# Only the canonical tests/fixtures tree is exempt from scanning; a directory merely named
# `fixtures` inside production code must stay visible to the checker.
BACKEND_CHECK_EXCLUDED_PREFIX = ("tests", "fixtures")


def is_excluded_backend_path(relative_path: Path) -> bool:
    """Return whether a repository-root-relative path is exempt from backend scanning."""
    if relative_path.parts[: len(BACKEND_CHECK_EXCLUDED_PREFIX)] == BACKEND_CHECK_EXCLUDED_PREFIX:
        return True
    return any(part in BACKEND_CHECK_EXCLUDED_PARTS for part in relative_path.parts)


def is_test_case_module(path: str) -> bool:
    relative = Path(path)
    return bool(relative.parts and relative.parts[0] == "tests" and relative.name.startswith("test_"))


def iter_backend_check_files(root: Path) -> list[Path]:
    roots = [root / directory for directory in BACKEND_CHECK_DIRECTORIES if (root / directory).is_dir()]
    if not roots:
        roots = [root]
    files: list[Path] = []
    for scan_root in roots:
        for path in sorted(scan_root.rglob("*.py")):
            relative = path.relative_to(root) if path.is_relative_to(root) else path
            if not is_excluded_backend_path(relative):
                files.append(path)
    return files
