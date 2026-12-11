"""Tests for check_empty_directories script."""

import io
from pathlib import Path
from unittest.mock import patch

import pytest
from pytest import MonkeyPatch

from scripts.lint.py.repo.check_empty_directories import (
    find_empty_directories,
    get_tracked_files_from_stdin,
    is_empty_or_init_only,
)


@pytest.fixture
def project_structure(tmp_path: Path) -> Path:
    """Create a sample project structure for testing."""
    # Create directory structure
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "package1").mkdir()
    (tmp_path / "src" / "package2").mkdir()
    (tmp_path / "src" / "package3").mkdir()
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "unit").mkdir()

    # Create some files
    (tmp_path / "src" / "package1" / "module.py").write_text("def foo(): pass")
    (tmp_path / "src" / "package2" / "__init__.py").write_text("")  # Empty __init__.py
    (tmp_path / "src" / "package3" / "__init__.py").write_text("# Just a comment")
    (tmp_path / "tests" / "unit" / "test_example.py").write_text("def test(): pass")

    return tmp_path


class TestGetTrackedFilesFromStdin:
    """Tests for getting tracked files from stdin."""

    def test_get_tracked_files_from_stdin_basic(self, tmp_path: Path) -> None:
        """Test reading file list from stdin."""
        stdin_data = "src/module.py\ntests/test_file.py\n"
        with patch("sys.stdin", io.StringIO(stdin_data)):
            tracked_files = get_tracked_files_from_stdin(tmp_path)
            assert len(tracked_files) == 2
            assert tmp_path / "src" / "module.py" in tracked_files
            assert tmp_path / "tests" / "test_file.py" in tracked_files

    def test_get_tracked_files_from_stdin_empty(self, tmp_path: Path) -> None:
        """Test reading empty stdin."""
        stdin_data = ""
        with patch("sys.stdin", io.StringIO(stdin_data)):
            tracked_files = get_tracked_files_from_stdin(tmp_path)
            assert len(tracked_files) == 0

    def test_get_tracked_files_from_stdin_with_blank_lines(self, tmp_path: Path) -> None:
        """Test reading stdin with blank lines."""
        stdin_data = "src/module.py\n\ntests/test_file.py\n\n"
        with patch("sys.stdin", io.StringIO(stdin_data)):
            tracked_files = get_tracked_files_from_stdin(tmp_path)
            assert len(tracked_files) == 2

    def test_get_tracked_files_from_stdin_whitespace(self, tmp_path: Path) -> None:
        """Test reading stdin with whitespace."""
        stdin_data = "  src/module.py  \n  tests/test_file.py  \n"
        with patch("sys.stdin", io.StringIO(stdin_data)):
            tracked_files = get_tracked_files_from_stdin(tmp_path)
            assert len(tracked_files) == 2
            # Whitespace should be stripped
            assert tmp_path / "src" / "module.py" in tracked_files


class TestIsEmptyOrInitOnly:
    """Tests for checking if directory is empty or init-only."""

    def test_completely_empty_directory(self, tmp_path: Path) -> None:
        """Test detection of completely empty directory."""
        empty_dir = tmp_path / "empty"
        empty_dir.mkdir()
        tracked_files: set[Path] = set()
        assert is_empty_or_init_only(empty_dir, tracked_files) is True

    def test_directory_with_files(self, tmp_path: Path) -> None:
        """Test that directory with files is not considered empty."""
        dir_with_files = tmp_path / "src"
        dir_with_files.mkdir()
        file1 = dir_with_files / "module.py"
        file1.write_text("def foo(): pass")
        tracked_files = {file1}
        assert is_empty_or_init_only(dir_with_files, tracked_files) is False

    def test_directory_with_empty_init_only(self, tmp_path: Path) -> None:
        """Test directory with only empty __init__.py."""
        init_dir = tmp_path / "package"
        init_dir.mkdir()
        init_file = init_dir / "__init__.py"
        init_file.write_text("")
        tracked_files = {init_file}
        assert is_empty_or_init_only(init_dir, tracked_files) is True

    def test_directory_with_comment_only_init(self, tmp_path: Path) -> None:
        """Test directory with __init__.py containing only comments."""
        init_dir = tmp_path / "package"
        init_dir.mkdir()
        init_file = init_dir / "__init__.py"
        init_file.write_text("# This is a comment\n# Another comment\n")
        tracked_files = {init_file}
        assert is_empty_or_init_only(init_dir, tracked_files) is True

    def test_directory_with_init_with_code(self, tmp_path: Path) -> None:
        """Test directory with __init__.py containing actual code."""
        init_dir = tmp_path / "package"
        init_dir.mkdir()
        init_file = init_dir / "__init__.py"
        init_file.write_text('"""Module docstring."""\n\nfrom .module import foo\n')
        tracked_files = {init_file}
        assert is_empty_or_init_only(init_dir, tracked_files) is False

    def test_directory_with_init_and_other_file(self, tmp_path: Path) -> None:
        """Test directory with __init__.py and other files."""
        package_dir = tmp_path / "package"
        package_dir.mkdir()
        init_file = package_dir / "__init__.py"
        module_file = package_dir / "module.py"
        init_file.write_text("")
        module_file.write_text("def foo(): pass")
        tracked_files = {init_file, module_file}
        assert is_empty_or_init_only(package_dir, tracked_files) is False

    def test_non_directory(self, tmp_path: Path) -> None:
        """Test that files are not considered directories."""
        file_path = tmp_path / "file.py"
        file_path.write_text("content")
        tracked_files = {file_path}
        assert is_empty_or_init_only(file_path, tracked_files) is False

    def test_directory_with_untracked_files(self, tmp_path: Path) -> None:
        """Test directory with untracked files (gitignored)."""
        dir_path = tmp_path / "package"
        dir_path.mkdir()
        tracked_file = dir_path / "__init__.py"
        untracked_file = dir_path / "temp.pyc"
        tracked_file.write_text("")
        untracked_file.write_text("binary content")
        tracked_files = {tracked_file}  # Only __init__.py is tracked
        assert is_empty_or_init_only(dir_path, tracked_files) is True

    def test_directory_with_hidden_subdirectory(self, tmp_path: Path) -> None:
        """Test that hidden subdirectories are ignored."""
        dir_path = tmp_path / "package"
        dir_path.mkdir()
        hidden_dir = dir_path / ".hidden"
        hidden_dir.mkdir()
        init_file = dir_path / "__init__.py"
        init_file.write_text("")
        hidden_file = hidden_dir / "file.py"
        hidden_file.write_text("content")
        tracked_files = {init_file, hidden_file}
        # Hidden directories should be ignored
        assert is_empty_or_init_only(dir_path, tracked_files) is True


class TestRecursiveEmptyChecking:
    """Tests for recursive empty directory checking."""

    def test_nested_empty_directories(self, tmp_path: Path) -> None:
        """Test nested empty directories are detected."""
        parent_dir = tmp_path / "parent"
        child_dir = parent_dir / "child"
        child_dir.mkdir(parents=True)
        tracked_files: set[Path] = set()
        assert is_empty_or_init_only(parent_dir, tracked_files) is True
        assert is_empty_or_init_only(child_dir, tracked_files) is True

    def test_nested_with_empty_init_files(self, tmp_path: Path) -> None:
        """Test nested directories with only empty __init__.py files."""
        parent_dir = tmp_path / "parent"
        child_dir = parent_dir / "child"
        child_dir.mkdir(parents=True)
        parent_init = parent_dir / "__init__.py"
        child_init = child_dir / "__init__.py"
        parent_init.write_text("# Parent comment")
        child_init.write_text("")
        tracked_files = {parent_init, child_init}
        assert is_empty_or_init_only(child_dir, tracked_files) is True
        assert is_empty_or_init_only(parent_dir, tracked_files) is True

    def test_nested_with_code_in_child(self, tmp_path: Path) -> None:
        """Test parent not empty when child has code."""
        parent_dir = tmp_path / "parent"
        child_dir = parent_dir / "child"
        child_dir.mkdir(parents=True)
        parent_init = parent_dir / "__init__.py"
        child_module = child_dir / "module.py"
        parent_init.write_text("")
        child_module.write_text("def foo(): pass")
        tracked_files = {parent_init, child_module}
        assert is_empty_or_init_only(child_dir, tracked_files) is False
        assert is_empty_or_init_only(parent_dir, tracked_files) is False


class TestFindEmptyDirectories:
    """Tests for finding empty directories."""

    def test_find_empty_directories_basic(self, tmp_path: Path) -> None:
        """Test finding empty directories in a structure."""
        src_dir = tmp_path / "src"
        empty_dir = src_dir / "empty"
        package_dir = src_dir / "package"
        empty_dir.mkdir(parents=True)
        package_dir.mkdir(parents=True)

        module_file = package_dir / "module.py"
        module_file.write_text("def foo(): pass")

        tracked_files = {module_file}
        empty_dirs = find_empty_directories(tmp_path, [src_dir], tracked_files)

        # empty_dir should be found as empty
        # But it won't be in tracked_dirs since it has no tracked files
        assert len(empty_dirs) == 0  # No tracked directories are empty

    def test_find_empty_directories_with_init(self, tmp_path: Path) -> None:
        """Test finding directories with only empty __init__.py."""
        src_dir = tmp_path / "src"
        package_dir = src_dir / "package"
        package_dir.mkdir(parents=True)
        init_file = package_dir / "__init__.py"
        init_file.write_text("")
        tracked_files = {init_file}

        empty_dirs = find_empty_directories(tmp_path, [src_dir], tracked_files)
        assert package_dir in empty_dirs

    def test_find_empty_directories_multiple(self, tmp_path: Path) -> None:
        """Test finding multiple empty directories."""
        src_dir = tmp_path / "src"
        package1 = src_dir / "package1"
        package2 = src_dir / "package2"
        package1.mkdir(parents=True)
        package2.mkdir(parents=True)

        init1 = package1 / "__init__.py"
        init2 = package2 / "__init__.py"
        init1.write_text("# Comment")
        init2.write_text("")

        tracked_files = {init1, init2}
        empty_dirs = find_empty_directories(tmp_path, [src_dir], tracked_files)
        assert len(empty_dirs) == 2
        assert package1 in empty_dirs
        assert package2 in empty_dirs

    def test_find_empty_directories_sorted(self, tmp_path: Path) -> None:
        """Test that results are sorted."""
        src_dir = tmp_path / "src"
        package_a = src_dir / "a_package"
        package_z = src_dir / "z_package"
        package_a.mkdir(parents=True)
        package_z.mkdir(parents=True)

        init_a = package_a / "__init__.py"
        init_z = package_z / "__init__.py"
        init_a.write_text("")
        init_z.write_text("")

        tracked_files = {init_a, init_z}
        empty_dirs = find_empty_directories(tmp_path, [src_dir], tracked_files)
        assert empty_dirs[0] < empty_dirs[1]  # Should be sorted

    def test_find_empty_directories_no_empty(self, tmp_path: Path) -> None:
        """Test when there are no empty directories."""
        src_dir = tmp_path / "src"
        package_dir = src_dir / "package"
        package_dir.mkdir(parents=True)

        init_file = package_dir / "__init__.py"
        module_file = package_dir / "module.py"
        init_file.write_text("")
        module_file.write_text("def foo(): pass")

        tracked_files = {init_file, module_file}
        empty_dirs = find_empty_directories(tmp_path, [src_dir], tracked_files)
        assert len(empty_dirs) == 0


class TestInitPyContentParsing:
    """Tests for __init__.py content parsing."""

    def test_init_with_docstring_only(self, tmp_path: Path) -> None:
        """Test __init__.py with only docstring (should be considered non-empty)."""
        package_dir = tmp_path / "package"
        package_dir.mkdir()
        init_file = package_dir / "__init__.py"
        init_file.write_text('"""Package docstring."""')
        tracked_files = {init_file}
        # Docstrings are code, not comments
        assert is_empty_or_init_only(package_dir, tracked_files) is False

    def test_init_with_whitespace_only(self, tmp_path: Path) -> None:
        """Test __init__.py with only whitespace."""
        package_dir = tmp_path / "package"
        package_dir.mkdir()
        init_file = package_dir / "__init__.py"
        init_file.write_text("   \n\n\t\n")
        tracked_files = {init_file}
        assert is_empty_or_init_only(package_dir, tracked_files) is True

    def test_init_with_comment_and_code(self, tmp_path: Path) -> None:
        """Test __init__.py with both comments and code."""
        package_dir = tmp_path / "package"
        package_dir.mkdir()
        init_file = package_dir / "__init__.py"
        init_file.write_text("# Comment\nfrom .module import foo")
        tracked_files = {init_file}
        assert is_empty_or_init_only(package_dir, tracked_files) is False

    def test_init_with_multiline_comment(self, tmp_path: Path) -> None:
        """Test __init__.py with multiline comments."""
        package_dir = tmp_path / "package"
        package_dir.mkdir()
        init_file = package_dir / "__init__.py"
        init_file.write_text("# Line 1\n# Line 2\n# Line 3\n")
        tracked_files = {init_file}
        assert is_empty_or_init_only(package_dir, tracked_files) is True

    def test_init_with_empty_lines_and_comments(self, tmp_path: Path) -> None:
        """Test __init__.py with empty lines and comments."""
        package_dir = tmp_path / "package"
        package_dir.mkdir()
        init_file = package_dir / "__init__.py"
        init_file.write_text("\n# Comment\n\n# Another comment\n\n")
        tracked_files = {init_file}
        assert is_empty_or_init_only(package_dir, tracked_files) is True


class TestMainFunctionIntegration:
    """Tests for main function integration."""

    def test_main_function_callable(self) -> None:
        """Test that main function is callable."""
        from scripts.lint.py.repo.check_empty_directories import main

        assert callable(main)

    def test_main_returns_zero_when_no_empty_dirs(
        self, tmp_path: Path, monkeypatch: MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """main() exits 0 and prints success message when no empty directories."""
        import scripts.lint.py.repo.check_empty_directories as mod

        # Build a minimal project: filomesa/ with a real module
        llm_dir = tmp_path / "filomesa" / "domain"
        llm_dir.mkdir(parents=True)
        real_file = llm_dir / "service.py"
        real_file.write_text("class Service: pass\n")

        stdin_content = "filomesa/domain/service.py\n"

        monkeypatch.setattr("scripts.lint.py.repo.check_empty_directories.Path.cwd", lambda: tmp_path)
        with patch("sys.stdin", io.StringIO(stdin_content)):
            result = mod.main()

        captured = capsys.readouterr()
        assert result == 0
        assert "No empty directories found." in captured.out

    def test_main_returns_one_when_empty_dirs_found(
        self, tmp_path: Path, monkeypatch: MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """main() exits 1 and lists empty directories."""
        import scripts.lint.py.repo.check_empty_directories as mod

        llm_dir = tmp_path / "filomesa" / "empty_pkg"
        llm_dir.mkdir(parents=True)
        init_file = llm_dir / "__init__.py"
        init_file.write_text("")

        stdin_content = "filomesa/empty_pkg/__init__.py\n"

        monkeypatch.setattr("scripts.lint.py.repo.check_empty_directories.Path.cwd", lambda: tmp_path)
        with patch("sys.stdin", io.StringIO(stdin_content)):
            result = mod.main()

        captured = capsys.readouterr()
        assert result == 1
        assert "Found empty or nearly-empty directories:" in captured.out
        assert "empty_pkg" in captured.out

    def test_main_skips_nonexistent_search_dirs(
        self, tmp_path: Path, monkeypatch: MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """main() silently skips search dirs that do not exist."""
        import scripts.lint.py.repo.check_empty_directories as mod

        # tmp_path has no filomesa/ or tests/ subdirectory
        monkeypatch.setattr("scripts.lint.py.repo.check_empty_directories.Path.cwd", lambda: tmp_path)
        with patch("sys.stdin", io.StringIO("")):
            result = mod.main()

        assert result == 0

    def test_main_reports_single_vs_plural(
        self, tmp_path: Path, monkeypatch: MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """main() uses 'directory' (singular) when exactly one empty dir is found."""
        import scripts.lint.py.repo.check_empty_directories as mod

        llm_dir = tmp_path / "filomesa" / "only_one"
        llm_dir.mkdir(parents=True)
        init_file = llm_dir / "__init__.py"
        init_file.write_text("")

        monkeypatch.setattr("scripts.lint.py.repo.check_empty_directories.Path.cwd", lambda: tmp_path)
        with patch("sys.stdin", io.StringIO("filomesa/only_one/__init__.py\n")):
            result = mod.main()

        captured = capsys.readouterr()
        assert result == 1
        assert "1 empty directory" in captured.out


class TestEdgeCases:
    """Tests for edge cases."""

    def test_symlink_handling(self, tmp_path: Path) -> None:
        """Test handling of symbolic links."""
        real_dir = tmp_path / "real"
        real_dir.mkdir()
        link_dir = tmp_path / "link"
        link_dir.symlink_to(real_dir)
        tracked_files: set[Path] = set()
        # Should handle symlinks gracefully
        result = is_empty_or_init_only(link_dir, tracked_files)
        assert isinstance(result, bool)

    def test_deeply_nested_structure(self, tmp_path: Path) -> None:
        """Test deeply nested directory structure."""
        current = tmp_path
        for i in range(10):
            current = current / f"level{i}"
            current.mkdir()

        init_file = current / "__init__.py"
        init_file.write_text("")
        tracked_files = {init_file}

        # Should handle deep nesting
        assert is_empty_or_init_only(current, tracked_files) is True

    def test_special_characters_in_path(self, tmp_path: Path) -> None:
        """Test paths with special characters."""
        special_dir = tmp_path / "package-name_v2.0"
        special_dir.mkdir()
        init_file = special_dir / "__init__.py"
        init_file.write_text("")
        tracked_files = {init_file}

        assert is_empty_or_init_only(special_dir, tracked_files) is True

    def test_directory_with_only_pycache(self, tmp_path: Path) -> None:
        """Test directory with only __pycache__ subdirectory."""
        package_dir = tmp_path / "package"
        pycache_dir = package_dir / "__pycache__"
        pycache_dir.mkdir(parents=True)
        init_file = package_dir / "__init__.py"
        init_file.write_text("")
        pyc_file = pycache_dir / "module.pyc"
        pyc_file.write_text("binary")

        tracked_files = {init_file}  # .pyc files typically not tracked
        # __pycache__ should be ignored (hidden directory starting with .)
        # Actually __pycache__ doesn't start with . so this test may need adjustment
        # But typically __pycache__ contents aren't in tracked_files anyway
        result = is_empty_or_init_only(package_dir, tracked_files)
        # Since __pycache__ dir has no tracked files, it should be ignored
        assert result is True
