from pathlib import Path

from scripts.packages.semantic_types.backend_paths import is_excluded_backend_path
from scripts.packages.semantic_types.backend_scanner import check_backend
from scripts.packages.semantic_types.policy import load_policy


def test_is_excluded_backend_path_limits_fixtures_exemption_to_canonical_directory() -> None:
    assert is_excluded_backend_path(Path("tests/fixtures/sample.py"))
    assert is_excluded_backend_path(Path("tests/fixtures/semantic_types/nested.py"))
    assert not is_excluded_backend_path(Path("filomesa/fixtures/sample.py"))
    assert not is_excluded_backend_path(Path("tests/unit/fixtures/sample.py"))
    assert not is_excluded_backend_path(Path("tests/fixtures_sibling/sample.py"))


def test_is_excluded_backend_path_keeps_pycache_excluded_everywhere() -> None:
    assert is_excluded_backend_path(Path("filomesa/domain/__pycache__/module.py"))
    assert is_excluded_backend_path(Path("tests/__pycache__/module.py"))
    assert not is_excluded_backend_path(Path("filomesa/domain/module.py"))


def test_backend_checker_skips_test_fixtures_directory(tmp_path: Path) -> None:
    package = tmp_path / "tests" / "fixtures"
    package.mkdir(parents=True)
    (package / "sample.py").write_text("def helper(session_id: str) -> None: ...\n", encoding="utf-8")

    assert check_backend(tmp_path, load_policy()) == []


def test_backend_checker_skips_nested_files_under_test_fixtures(tmp_path: Path) -> None:
    package = tmp_path / "tests" / "fixtures" / "semantic_types"
    package.mkdir(parents=True)
    (package / "sample.py").write_text("def helper(session_id: str) -> None: ...\n", encoding="utf-8")

    assert check_backend(tmp_path, load_policy()) == []


def test_backend_checker_scans_fixtures_named_directory_inside_production_code(tmp_path: Path) -> None:
    package = tmp_path / "filomesa" / "fixtures"
    package.mkdir(parents=True)
    (package / "sample.py").write_text("def helper(session_id: str) -> None: ...\n", encoding="utf-8")

    issues = check_backend(tmp_path, load_policy())

    assert len(issues) == 1
    assert issues[0].startswith("filomesa/fixtures/sample.py:1:1: SEMTYP001")
    assert 'identifier "session_id" must use SessionId, not str' in issues[0]


def test_backend_checker_scans_noncanonical_fixtures_directory_under_tests(tmp_path: Path) -> None:
    package = tmp_path / "tests" / "unit" / "fixtures"
    package.mkdir(parents=True)
    (package / "helpers.py").write_text("def helper(session_id: str) -> None: ...\n", encoding="utf-8")

    issues = check_backend(tmp_path, load_policy())

    assert len(issues) == 1
    assert issues[0].startswith("tests/unit/fixtures/helpers.py:1:1: SEMTYP001")
