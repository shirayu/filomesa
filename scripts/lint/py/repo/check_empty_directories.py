#!/usr/bin/env python3
"""Check for empty or nearly-empty directories in the project.

Detects directories that only contain __init__.py or similar boilerplate files.
Reads git tracked files from stdin.
"""

import sys
from pathlib import Path


def get_tracked_files_from_stdin(root: Path) -> set[Path]:
    """Get all files tracked by git from stdin."""
    tracked_files: set[Path] = set()
    for line in sys.stdin:
        line = line.strip()
        if line:
            tracked_files.add(root / Path(line))
    return tracked_files


def is_empty_or_init_only(directory: Path, tracked_files: set[Path]) -> bool:
    """Check if directory is empty or contains only __init__.py recursively."""
    if not directory.is_dir():
        return False

    # Get all files in this directory
    all_files = [f for f in directory.iterdir() if f.is_file()]
    # Filter to only tracked files (not gitignored)
    files = [f for f in all_files if f in tracked_files]
    # Get all subdirectories that are not hidden
    all_dirs = [d for d in directory.iterdir() if d.is_dir() and not d.name.startswith(".")]
    # Filter to only directories that contain tracked files
    dirs = [d for d in all_dirs if any(f in tracked_files for f in d.rglob("*") if f.is_file())]

    # Empty directory (no tracked files, no subdirectories with tracked files)
    if not files and not dirs:
        return True

    # Only __init__.py (empty or with minimal content)
    if len(files) == 1 and files[0].name == "__init__.py":
        content = files[0].read_text().strip()
        # Consider it empty if file is empty or only contains comments
        is_init_empty = not content or all(
            line.startswith("#") for line in (line.strip() for line in content.splitlines()) if line
        )

        if not is_init_empty:
            return False

        # Check if all subdirectories are also empty
        if not dirs:
            return True

        return all(is_empty_or_init_only(d, tracked_files) for d in dirs)

    return False


def find_empty_directories(root: Path, search_dirs: list[Path], tracked_files: set[Path]) -> list[Path]:
    """Find all empty or nearly-empty directories recursively."""
    # Get unique directory paths from tracked files
    tracked_dirs = {f.parent for f in tracked_files}

    empty_dirs: list[Path] = []

    for search_dir in search_dirs:
        for item in search_dir.rglob("*"):
            if not item.is_dir():
                continue

            # Only check directories that contain tracked files
            if item not in tracked_dirs:
                continue

            if is_empty_or_init_only(item, tracked_files):
                empty_dirs.append(item)

    return sorted(empty_dirs)


def run_check(root: Path, search_dirs: list[Path], tracked_files: set[Path]) -> list[Path]:
    empty_dirs: list[Path] = []
    for search_dir in search_dirs:
        if search_dir.exists():
            empty_dirs.extend(find_empty_directories(search_dir, [search_dir], tracked_files))
    return empty_dirs


def main() -> int:
    """Main entry point."""
    root = Path.cwd()

    # Check both backend and frontend directories
    search_dirs = [root / "filomesa", root / "tests"]

    # Get tracked files from stdin (provided by git ls-files)
    tracked_files = get_tracked_files_from_stdin(root)

    empty_dirs = run_check(root, search_dirs, tracked_files)

    if empty_dirs:
        print("Found empty or nearly-empty directories:")
        for dir_path in empty_dirs:
            relative_path = dir_path.relative_to(root)
            print(f"  - {relative_path}")
        print(f"\nTotal: {len(empty_dirs)} empty director{'y' if len(empty_dirs) == 1 else 'ies'}")
        return 1

    print("No empty directories found.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
