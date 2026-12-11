"""Tests for scripts.audit.codebase.count_codebase module."""

from __future__ import annotations

import stat
from pathlib import Path

from scripts.audit.codebase.count_codebase import count_lines


class TestCountLines:
    """Tests for count_lines function focusing on error handling."""

    def test_counts_text_files_matching_predicate(self, tmp_path: Path) -> None:
        """Verify count_lines correctly counts lines in matching files."""
        # Create test files
        py_file = tmp_path / "test.py"
        py_file.write_text("line1\nline2\nline3\n", encoding="utf-8")

        txt_file = tmp_path / "test.txt"
        txt_file.write_text("line1\nline2\n", encoding="utf-8")

        # Count only .py files
        count = count_lines(tmp_path, lambda p: p.suffix == ".py")
        assert count == 3

        # Count only .txt files
        count = count_lines(tmp_path, lambda p: p.suffix == ".txt")
        assert count == 2

    def test_skips_binary_files_with_unicode_decode_error(self, tmp_path: Path) -> None:
        """Ensure count_lines silently skips binary files that raise UnicodeDecodeError."""
        # Create a binary file
        binary_file = tmp_path / "binary.bin"
        binary_file.write_bytes(b"\xff\xfe\x00\x01\x02\x03")

        # Create a text file
        text_file = tmp_path / "text.py"
        text_file.write_text("line1\nline2\n", encoding="utf-8")

        # Count should skip binary file and only count text file
        count = count_lines(tmp_path, lambda p: True)
        assert count == 2

    def test_skips_files_with_permission_error(self, tmp_path: Path) -> None:
        """Ensure count_lines silently skips files that raise PermissionError."""
        # Create a file
        protected_file = tmp_path / "protected.py"
        protected_file.write_text("line1\nline2\nline3\n", encoding="utf-8")

        # Create another file that will be readable
        readable_file = tmp_path / "readable.py"
        readable_file.write_text("line1\n", encoding="utf-8")

        # Make the file unreadable (Unix-like systems only)
        try:
            protected_file.chmod(0o000)
            count = count_lines(tmp_path, lambda p: p.suffix == ".py")
            # Should only count the readable file
            assert count == 1
        finally:
            # Restore permissions for cleanup
            protected_file.chmod(stat.S_IRUSR | stat.S_IWUSR)

    def test_handles_mixed_valid_and_invalid_files(self, tmp_path: Path) -> None:
        """Verify count_lines handles a mix of valid text, binary, and restricted files."""
        # Valid text file
        valid1 = tmp_path / "valid1.py"
        valid1.write_text("line1\nline2\n", encoding="utf-8")

        # Binary file
        binary = tmp_path / "binary.py"
        binary.write_bytes(b"\xff\xfe\x00\x01")

        # Another valid text file
        valid2 = tmp_path / "valid2.py"
        valid2.write_text("line1\nline2\nline3\n", encoding="utf-8")

        # Should count only valid files (2 + 3 = 5)
        count = count_lines(tmp_path, lambda p: p.suffix == ".py")
        assert count == 5

    def test_counts_files_in_nested_directories(self, tmp_path: Path) -> None:
        """Ensure count_lines recursively processes nested directories."""
        # Create nested structure
        subdir1 = tmp_path / "subdir1"
        subdir1.mkdir()
        (subdir1 / "file1.py").write_text("line1\nline2\n", encoding="utf-8")

        subdir2 = subdir1 / "subdir2"
        subdir2.mkdir()
        (subdir2 / "file2.py").write_text("line1\nline2\nline3\n", encoding="utf-8")

        # Should count files in all directories
        count = count_lines(tmp_path, lambda p: p.suffix == ".py")
        assert count == 5

    def test_empty_directory_returns_zero(self, tmp_path: Path) -> None:
        """Verify count_lines returns 0 for empty directory."""
        count = count_lines(tmp_path, lambda p: p.suffix == ".py")
        assert count == 0

    def test_predicate_filters_correctly(self, tmp_path: Path) -> None:
        """Test that predicate function correctly filters files."""
        # Create files with different extensions
        (tmp_path / "test.py").write_text("1\n2\n", encoding="utf-8")
        (tmp_path / "test.js").write_text("1\n2\n3\n", encoding="utf-8")
        (tmp_path / "test.txt").write_text("1\n", encoding="utf-8")

        # Count only .py files
        py_count = count_lines(tmp_path, lambda p: p.suffix == ".py")
        assert py_count == 2

        # Count only .js files
        js_count = count_lines(tmp_path, lambda p: p.suffix == ".js")
        assert js_count == 3

        # Count both .py and .js files
        py_js_count = count_lines(tmp_path, lambda p: p.suffix in {".py", ".js"})
        assert py_js_count == 5
