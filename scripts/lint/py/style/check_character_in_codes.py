#!/usr/bin/env python3
"""
Check for invalid characters in source code files.

This script scans source files for characters outside the allowed ranges,
while permitting ASCII, emojis, and other specified Unicode characters.
"""

import io
import os
import sys
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict


def _repo_root() -> Path:
    path = Path(__file__).resolve()
    scripts_index = path.parts.index("scripts")
    return Path(*path.parts[:scripts_index])


# ASCII characters (0x00-0x7F) are always allowed
# Emojis and other allowed Unicode ranges
ALLOWED_UNICODE_RANGES = [
    # Emoji ranges
    (0x1F600, 0x1F64F),  # Emoticons
    (0x1F300, 0x1F5FF),  # Misc Symbols and Pictographs
    (0x1F680, 0x1F6FF),  # Transport and Map Symbols
    (0x1F7E0, 0x1F7EB),  # Geometric Shapes Extended-A (includes colored circles)
    (0x1F1E0, 0x1F1FF),  # Regional Indicator Symbols (flags)
    (0x2600, 0x26FF),  # Misc symbols
    (0x2700, 0x27BF),  # Dingbats
    (0xFE00, 0xFE0F),  # Variation Selectors
    (0x1F900, 0x1F9FF),  # Supplemental Symbols and Pictographs
    (0x1F018, 0x1F0FF),  # Mahjong/Domino tiles
    # Common symbols that might be needed
    (0x00A0, 0x00BF),  # Latin-1 Supplement (includes ©, ®, etc.)
    (0x2000, 0x206F),  # General Punctuation
    (0x20A0, 0x20CF),  # Currency Symbols
    (0x2100, 0x214F),  # Letterlike Symbols
    (0x2190, 0x21FF),  # Arrows (includes → U+2192)
    (0x2200, 0x22FF),  # Mathematical Operators
    (0x2500, 0x257F),  # Box Drawing
    (0x25A0, 0x25FF),  # Geometric Shapes
]

TARGET_EXTENSIONS: frozenset[str] = frozenset({".ts", ".tsx", ".js", ".jsx", ".md", ".yml", ".yaml", ".py"})

ADDITIONAL_EXCLUDES: frozenset[str] = frozenset(
    {
        "plan",  # Project planning documents
        ".git",
        "locales",  # Internationalization files (may contain non-ASCII text)
    }
)


class _MappingScriptModel(BaseModel):
    """Provide dict-like behavior expected by existing tests."""

    model_config = ConfigDict(frozen=True)

    def __getitem__(self, key: str) -> Any:
        return getattr(self, key)

    def __contains__(self, key: object) -> bool:
        return isinstance(key, str) and hasattr(self, key)


class InvalidCharacter(_MappingScriptModel):
    """Character that violates the allowed range in a given file."""

    char: str
    column: int


class CharacterViolation(_MappingScriptModel):
    """Invalid character occurrences for a specific line."""

    line_num: int
    line_content: str
    invalid_chars: list[InvalidCharacter]


def is_ascii(char: str) -> bool:
    """Check if character is ASCII (0x00-0x7F)."""
    return ord(char) <= 0x7F


def is_allowed_unicode(char: str) -> bool:
    """Check if character is in allowed Unicode ranges."""
    char_code = ord(char)
    for start, end in ALLOWED_UNICODE_RANGES:
        if start <= char_code <= end:
            return True
    return False


def is_allowed_character(char: str) -> bool:
    """Check if character is allowed (ASCII or allowed Unicode)."""
    return is_ascii(char) or is_allowed_unicode(char)


def check_file_characters(file_path: Path) -> list[CharacterViolation]:
    """Check a file for non-allowed characters."""
    violations: list[CharacterViolation] = []

    try:
        with open(file_path, encoding="utf-8", errors="ignore") as f:
            for line_num, line in enumerate(f, 1):
                if "character: ignore" in line:
                    continue
                if line.isascii():
                    continue

                invalid_chars = [
                    InvalidCharacter(char=char, column=col_num + 1)
                    for col_num, char in enumerate(line)
                    if not is_allowed_character(char)
                ]

                if invalid_chars:
                    violations.append(
                        CharacterViolation(line_num=line_num, line_content=line.rstrip(), invalid_chars=invalid_chars)
                    )

    except Exception as e:
        print(f"Warning: Could not read {file_path}: {e}", file=sys.stderr)

    return violations


def format_unicode_info(char: str) -> str:
    """Format Unicode character information."""
    return f"{char} (U+{ord(char):04X})"


def get_file_extension(file_path: Path) -> str:
    """Get file extension."""
    return file_path.suffix


def run_check(project_root: Path, candidate_paths: Iterable[str]) -> list[tuple[Path, list[CharacterViolation]]]:
    violated_files: list[tuple[Path, list[CharacterViolation]]] = []

    for relative_path in candidate_paths:
        if not relative_path:
            continue
        path = Path(relative_path)
        if path.suffix not in TARGET_EXTENSIONS or ADDITIONAL_EXCLUDES.intersection(path.parts):
            continue
        file_path = project_root / path
        if not file_path.is_file():
            continue

        violations = check_file_characters(file_path)
        if violations:
            violated_files.append((file_path, violations))

    return violated_files


def main() -> int:
    """Main function to check all source files."""
    # Ensure stdout is in blocking mode to prevent BlockingIOError when piping
    try:
        os.set_blocking(sys.stdout.fileno(), True)
    except AttributeError, io.UnsupportedOperation:
        # stdout doesn't support fileno() (e.g., in tests with StringIO)
        pass

    project_root = _repo_root()
    candidate_paths = sys.stdin.read().split("\0")
    violated_files = run_check(project_root, candidate_paths)

    if not violated_files:
        print("✓ No invalid characters found in source code.")
        return 0

    print("ERROR: Invalid characters found in source code:")
    print()

    for file_path, violations in violated_files:
        relative_path = file_path.relative_to(project_root)
        print(f"{relative_path}:")

        for violation in violations:
            line_num = violation.line_num
            line_content = violation.line_content
            invalid_chars = violation.invalid_chars

            print(f"  Line {line_num}: {line_content}")
            char_info = [format_unicode_info(char.char) for char in invalid_chars]
            print(f"    Invalid characters: {', '.join(char_info)}")
            print()

    print(f"Found {len(violated_files)} files with invalid characters.")
    print(f"Total violations: {sum(len(violations) for _, violations in violated_files)}")
    return 1


if __name__ == "__main__":
    sys.exit(main())
