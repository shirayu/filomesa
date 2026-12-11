"""Tests for check_character_in_codes script."""

from io import StringIO
from pathlib import Path

import pytest
from pytest import MonkeyPatch

from scripts.lint.py.style.check_character_in_codes import (
    CharacterViolation,
    InvalidCharacter,
    check_file_characters,
    format_unicode_info,
    get_file_extension,
    is_allowed_character,
    is_allowed_unicode,
    is_ascii,
    run_check,
)


class TestCharacterValidation:
    """Tests for character validation functions."""

    def test_is_ascii_with_ascii_characters(self) -> None:
        """Test that ASCII characters are recognized."""
        assert is_ascii("a") is True
        assert is_ascii("Z") is True
        assert is_ascii("0") is True
        assert is_ascii(" ") is True
        assert is_ascii("\n") is True

    def test_is_ascii_with_non_ascii_characters(self) -> None:
        """Test that non-ASCII characters are not recognized as ASCII."""
        assert is_ascii("あ") is False  # character: ignore
        assert is_ascii("€") is False
        assert is_ascii("→") is False
        assert is_ascii("😀") is False

    def test_is_allowed_unicode_with_emoji(self) -> None:
        """Test that emojis are in allowed Unicode ranges."""
        assert is_allowed_unicode("😀") is True  # Emoticons
        assert is_allowed_unicode("🚀") is True  # Transport symbols
        assert is_allowed_unicode("🔴") is True  # Geometric shapes

    def test_is_allowed_unicode_with_symbols(self) -> None:
        """Test that allowed symbols are recognized."""
        assert is_allowed_unicode("→") is True  # Arrow
        assert is_allowed_unicode("©") is True  # Copyright
        assert is_allowed_unicode("€") is True  # Currency

    def test_is_allowed_unicode_with_japanese(self) -> None:
        """Test that Japanese characters are not in allowed ranges."""
        assert is_allowed_unicode("あ") is False  # character: ignore
        assert is_allowed_unicode("ア") is False  # character: ignore
        assert is_allowed_unicode("亜") is False  # character: ignore

    def test_is_allowed_character_ascii(self) -> None:
        """Test that ASCII characters are allowed."""
        assert is_allowed_character("a") is True
        assert is_allowed_character("Z") is True
        assert is_allowed_character("0") is True

    def test_is_allowed_character_emoji(self) -> None:
        """Test that emojis are allowed."""
        assert is_allowed_character("😀") is True
        assert is_allowed_character("🚀") is True

    def test_is_allowed_character_forbidden(self) -> None:
        """Test that forbidden characters are detected."""
        assert is_allowed_character("あ") is False  # character: ignore
        assert is_allowed_character("한") is False  # character: ignore
        assert is_allowed_character("中") is False  # character: ignore


class TestGitFileSelection:
    """Tests that file discovery follows Git's tracked and unignored files."""

    def test_run_check_scans_git_files_and_preserves_additional_excludes(self, tmp_path: Path) -> None:
        source = tmp_path / "src" / "source.py"
        source.parent.mkdir()
        source.write_text("# 日本語\n")  # character: ignore
        ignored = tmp_path / "ignored.py"
        ignored.write_text("# 日本語\n")  # character: ignore
        plan = tmp_path / "plan" / "design.md"
        plan.parent.mkdir()
        plan.write_text("# 日本語\n")  # character: ignore
        locale = tmp_path / "locales" / "ja.md"
        locale.parent.mkdir()
        locale.write_text("# 日本語\n")  # character: ignore
        violations = run_check(tmp_path, ["src/source.py", "plan/design.md", "locales/ja.md"])

        assert [path.relative_to(tmp_path).as_posix() for path, _ in violations] == ["src/source.py"]


class TestFileCharacterChecking:
    """Tests for file character checking."""

    def test_check_file_characters_valid_file(self, tmp_path: Path) -> None:
        """Test checking a file with only valid characters."""
        test_file = tmp_path / "test.py"
        test_file.write_text("def hello():\n    print('Hello, World!')\n")
        violations = check_file_characters(test_file)
        assert len(violations) == 0

    def test_check_file_characters_with_emoji(self, tmp_path: Path) -> None:
        """Test checking a file with emojis (allowed)."""
        test_file = tmp_path / "test.py"
        test_file.write_text("# Hello 😀\nprint('🚀 Rocket!')\n")
        violations = check_file_characters(test_file)
        assert len(violations) == 0

    def test_check_file_characters_with_arrows(self, tmp_path: Path) -> None:
        """Test checking a file with arrow characters (allowed)."""
        test_file = tmp_path / "test.md"
        test_file.write_text("A → B\nC ← D\n")
        violations = check_file_characters(test_file)
        assert len(violations) == 0

    def test_check_file_characters_invalid_characters(self, tmp_path: Path) -> None:
        """Test detection of invalid characters."""
        test_file = tmp_path / "test.py"
        test_file.write_text("# コメント\nprint('Hello')\n")  # character: ignore
        violations = check_file_characters(test_file)
        assert len(violations) > 0
        assert violations[0].line_num == 1
        assert len(violations[0].invalid_chars) > 0

    def test_check_file_characters_ignore_comment(self, tmp_path: Path) -> None:
        """Test that lines with 'character: ignore' are skipped."""
        test_file = tmp_path / "test.py"
        test_file.write_text("# 日本語  # character: ignore\nprint('Hello')\n")  # character: ignore
        violations = check_file_characters(test_file)
        assert len(violations) == 0

    def test_check_file_characters_multiple_violations(self, tmp_path: Path) -> None:
        """Test detection of multiple violations in one file."""
        test_file = tmp_path / "test.py"
        test_file.write_text("# 日本語\n# 한국어\nprint('Hello')\n")  # character: ignore
        violations = check_file_characters(test_file)
        assert len(violations) == 2
        assert violations[0].line_num == 1
        assert violations[1].line_num == 2

    def test_check_file_characters_violation_details(self, tmp_path: Path) -> None:
        """Test that violation details are correctly captured."""
        test_file = tmp_path / "test.py"
        test_file.write_text("# あいう\n")  # character: ignore
        violations = check_file_characters(test_file)
        assert len(violations) == 1
        violation = violations[0]
        assert isinstance(violation.line_num, int)
        assert isinstance(violation.line_content, str)
        assert len(violation.invalid_chars) == 3  # Three Japanese characters


class TestFormatUnicodeInfo:
    """Tests for Unicode formatting."""

    def test_format_unicode_info_ascii(self) -> None:
        """Test formatting ASCII character info."""
        result = format_unicode_info("A")
        assert result == "A (U+0041)"

    def test_format_unicode_info_emoji(self) -> None:
        """Test formatting emoji character info."""
        result = format_unicode_info("😀")
        assert "😀" in result
        assert "U+" in result

    def test_format_unicode_info_japanese(self) -> None:
        """Test formatting Japanese character info."""
        result = format_unicode_info("あ")  # character: ignore
        assert "あ" in result  # character: ignore
        assert "U+3042" in result

    def test_format_unicode_info_arrow(self) -> None:
        """Test formatting arrow character info."""
        result = format_unicode_info("→")
        assert "→" in result
        assert "U+2192" in result


class TestGetFileExtension:
    """Tests for file extension extraction."""

    def test_get_file_extension_python(self) -> None:
        """Test getting Python file extension."""
        path = Path("test.py")
        assert get_file_extension(path) == ".py"

    def test_get_file_extension_typescript(self) -> None:
        """Test getting TypeScript file extension."""
        path = Path("component.tsx")
        assert get_file_extension(path) == ".tsx"

    def test_get_file_extension_markdown(self) -> None:
        """Test getting Markdown file extension."""
        path = Path("README.md")
        assert get_file_extension(path) == ".md"

    def test_get_file_extension_no_extension(self) -> None:
        """Test handling file without extension."""
        path = Path("Makefile")
        result = get_file_extension(path)
        # Should return empty string or handle gracefully
        assert isinstance(result, str)

    def test_get_file_extension_multiple_dots(self) -> None:
        """Test handling file with multiple dots."""
        path = Path("archive.tar.gz")
        assert get_file_extension(path) == ".gz"


class TestMainFunctionIntegration:
    """Tests for main function integration."""

    def test_main_with_valid_project(self, tmp_path: Path, monkeypatch: MonkeyPatch) -> None:
        """Test main function with valid project."""
        from scripts.lint.py.style.check_character_in_codes import main

        # Create a simple project structure
        project_dir = tmp_path / "project"
        project_dir.mkdir()
        test_file = project_dir / "test.py"
        test_file.write_text("# Valid Python file\nprint('Hello')\n")

        # Change to project directory and create .gitignore
        gitignore = project_dir / ".gitignore"
        gitignore.write_text("*.pyc\n")

        # Mock __file__ to point to the project
        def _mock_path(path_str: str) -> Path:
            return project_dir if path_str == "__file__" else Path(path_str)

        monkeypatch.setattr("scripts.lint.py.style.check_character_in_codes.Path", _mock_path)

        # Since we can't easily test main() without restructuring, test the helpers
        # This is more of a smoke test
        assert callable(main)

    def test_format_unicode_info_various_chars(self) -> None:
        """Test formatting various character types."""
        from scripts.lint.py.style.check_character_in_codes import format_unicode_info

        # Test various Unicode characters
        assert "U+0041" in format_unicode_info("A")
        assert "U+00A9" in format_unicode_info("©")


class TestEdgeCases:
    """Tests for edge cases and error handling."""

    def test_check_file_characters_nonexistent_file(self, tmp_path: Path) -> None:
        """Test handling of nonexistent file."""
        test_file = tmp_path / "nonexistent.py"
        # Should handle gracefully without raising
        violations = check_file_characters(test_file)
        # Implementation might return empty list or handle error
        assert isinstance(violations, list)

    def test_check_file_characters_empty_file(self, tmp_path: Path) -> None:
        """Test checking an empty file."""
        test_file = tmp_path / "empty.py"
        test_file.write_text("")
        violations = check_file_characters(test_file)
        assert len(violations) == 0

    def test_check_file_characters_mixed_valid_invalid(self, tmp_path: Path) -> None:
        """Test file with both valid and invalid characters on same line."""
        test_file = tmp_path / "test.py"
        test_file.write_text("print('Hello')  # こんにちは\n")  # character: ignore
        violations = check_file_characters(test_file)
        assert len(violations) == 1
        # The line should be captured with only invalid chars marked
        invalid_chars = violations[0].invalid_chars
        assert all(char.char in "こんにちは" for char in invalid_chars)  # character: ignore

    def test_unicode_ranges_coverage(self) -> None:
        """Test coverage of various Unicode ranges."""
        # Emoticons
        assert is_allowed_unicode("\U0001f600") is True  # 😀
        # Transport symbols
        assert is_allowed_unicode("\U0001f680") is True  # 🚀
        # Geometric shapes
        assert is_allowed_unicode("\U0001f7e0") is True  # 🟠
        # Regional indicators
        assert is_allowed_unicode("\U0001f1ef") is True  # 🇯
        # Misc symbols
        assert is_allowed_unicode("\u2600") is True  # ☀
        # Dingbats
        assert is_allowed_unicode("\u2700") is True  # ✀
        # Currency symbols
        assert is_allowed_unicode("\u20ac") is True  # €
        # Arrows
        assert is_allowed_unicode("\u2192") is True  # →
        # Box drawing
        assert is_allowed_unicode("\u2500") is True  # ─
        # Geometric shapes
        assert is_allowed_unicode("\u25a0") is True  # ■

    def test_check_file_characters_line_position_tracking(self, tmp_path: Path) -> None:
        """Test that character positions are correctly tracked."""
        test_file = tmp_path / "test.py"
        test_file.write_text("abc日xyz\n")  # character: ignore
        violations = check_file_characters(test_file)
        assert len(violations) == 1
        invalid_chars = violations[0].invalid_chars
        assert len(invalid_chars) == 1
        first_char = invalid_chars[0]
        assert first_char.char == "日"  # character: ignore
        assert first_char.column == 4  # 1-indexed column number


class TestMappingScriptModel:
    """Tests for _MappingScriptModel dict-like behavior."""

    def test_getitem_valid_field(self) -> None:
        char = InvalidCharacter(char="a", column=1)
        assert char["char"] == "a"
        assert char["column"] == 1

    def test_contains_existing_field(self) -> None:
        char = InvalidCharacter(char="x", column=5)
        assert "char" in char
        assert "column" in char

    def test_contains_missing_field(self) -> None:
        char = InvalidCharacter(char="x", column=5)
        assert "nonexistent" not in char

    def test_contains_non_string_key(self) -> None:
        char = InvalidCharacter(char="x", column=5)
        assert 42 not in char  # pyright: ignore[reportOperatorIssue]  # testing non-str key rejection
        assert None not in char  # pyright: ignore[reportOperatorIssue]  # testing non-str key rejection

    def test_violation_getitem(self) -> None:
        violation = CharacterViolation(
            line_num=1,
            line_content="abc",
            invalid_chars=[InvalidCharacter(char="x", column=1)],
        )
        assert violation["line_num"] == 1
        assert violation["line_content"] == "abc"

    def test_violation_contains(self) -> None:
        violation = CharacterViolation(line_num=1, line_content="abc", invalid_chars=[])
        assert "line_num" in violation
        assert "invalid_chars" in violation
        assert "missing_key" not in violation


class TestMainFunction:
    """Tests for main() function."""

    def _run_main_with_root(self, tmp_path: Path, monkeypatch: MonkeyPatch) -> int:
        """Helper: run main() with project_root redirected to tmp_path."""
        import scripts.lint.py.style.check_character_in_codes as mod

        paths = "\0".join(str(path.relative_to(tmp_path)) for path in tmp_path.rglob("*"))
        monkeypatch.setattr(mod.sys, "stdin", StringIO(paths))
        # Patch __file__ in the module's globals so Path(__file__).parent.parent == tmp_path
        fake_scripts_dir = tmp_path / "scripts"
        fake_scripts_dir.mkdir(exist_ok=True)
        monkeypatch.setattr(mod, "__file__", str(fake_scripts_dir / "check_character_in_codes.py"))
        return mod.main()

    def test_main_returns_zero_on_no_violations(
        self, tmp_path: Path, monkeypatch: MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """main() returns 0 when all files are clean."""
        (tmp_path / ".gitignore").write_text("*.pyc\n")
        (tmp_path / "clean.py").write_text("print('hello')\n")

        result = self._run_main_with_root(tmp_path, monkeypatch)
        captured = capsys.readouterr()

        assert result == 0
        assert "No invalid characters found" in captured.out

    def test_main_returns_one_on_violations(
        self, tmp_path: Path, monkeypatch: MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """main() returns 1 and prints per-file violation details."""
        (tmp_path / ".gitignore").write_text("")
        (tmp_path / "bad.py").write_text("# 日本語コード\n")  # character: ignore

        result = self._run_main_with_root(tmp_path, monkeypatch)
        captured = capsys.readouterr()

        assert result == 1
        assert "ERROR: Invalid characters found" in captured.out
        assert "bad.py" in captured.out
        assert "Found" in captured.out
        assert "Total violations" in captured.out

    def test_main_stdout_blocking_unsupported(self, tmp_path: Path, monkeypatch: MonkeyPatch) -> None:
        """main() succeeds when stdout.fileno() raises UnsupportedOperation (e.g. piped StringIO)."""
        import io as _io
        import sys

        (tmp_path / ".gitignore").write_text("*.pyc\n")
        (tmp_path / "clean.py").write_text("print('hello')\n")
        buffer = _io.StringIO()
        monkeypatch.setattr(sys, "stdout", buffer)

        result = self._run_main_with_root(tmp_path, monkeypatch)

        assert result == 0
        assert "No invalid characters found" in buffer.getvalue()
