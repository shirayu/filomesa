"""Tests for UowViolationsFormatter."""

from pathlib import Path

from scripts.packages.architecture_checker.formatters.uow_violations_formatter import UowViolationsFormatter
from scripts.packages.architecture_checker.models.violations import UnitOfWorkViolation


def make_violation(
    class_name: str = "SomeUseCase",
    method_name: str = "execute",
    repositories_used: list[str] | None = None,
    reason: str = "Uses multiple repos",
    file_path: Path | None = None,
) -> UnitOfWorkViolation:
    return UnitOfWorkViolation(
        file_path=file_path or Path("/project/usecase/some_usecase.py"),
        class_name=class_name,
        method_name=method_name,
        repositories_used=repositories_used or ["_user_repo", "_session_repo"],
        reason=reason,
    )


class TestUowViolationsFormatterNoViolations:
    def test_format_no_violations_contains_header(self, tmp_path: Path) -> None:
        fmt = UowViolationsFormatter(project_root=tmp_path)
        result = fmt.format([])
        assert "UNIT OF WORK PATTERN VIOLATIONS" in result

    def test_format_no_violations_contains_guidance(self, tmp_path: Path) -> None:
        fmt = UowViolationsFormatter(project_root=tmp_path)
        result = fmt.format([])
        assert "Unit of Work Pattern Guidance:" in result


class TestUowViolationsFormatterSingleViolation:
    def test_violation_class_name_in_output(self, tmp_path: Path) -> None:
        v = make_violation(class_name="CreateOrderUseCase")
        fmt = UowViolationsFormatter(project_root=tmp_path)
        result = fmt.format([v])
        assert "CreateOrderUseCase" in result

    def test_violation_method_name_in_output(self, tmp_path: Path) -> None:
        v = make_violation(method_name="execute")
        fmt = UowViolationsFormatter(project_root=tmp_path)
        result = fmt.format([v])
        assert "execute" in result

    def test_violation_repositories_in_output(self, tmp_path: Path) -> None:
        v = make_violation(repositories_used=["_user_repo", "_order_repo"])
        fmt = UowViolationsFormatter(project_root=tmp_path)
        result = fmt.format([v])
        assert "_user_repo" in result
        assert "_order_repo" in result

    def test_violation_reason_in_output(self, tmp_path: Path) -> None:
        v = make_violation(reason="Uses multiple repositories without UoW")
        fmt = UowViolationsFormatter(project_root=tmp_path)
        result = fmt.format([v])
        assert "Uses multiple repositories without UoW" in result

    def test_relative_path_in_output(self, tmp_path: Path) -> None:
        file_path = tmp_path / "usecase" / "order.py"
        file_path.parent.mkdir(parents=True)
        file_path.touch()
        v = make_violation(file_path=file_path)
        fmt = UowViolationsFormatter(project_root=tmp_path)
        result = fmt.format([v])
        assert "order.py" in result
        assert str(tmp_path) not in result


class TestUowViolationsFormatterMultipleViolations:
    def test_multiple_violations_all_shown(self, tmp_path: Path) -> None:
        v1 = make_violation(class_name="UseCase1")
        v2 = make_violation(class_name="UseCase2")
        fmt = UowViolationsFormatter(project_root=tmp_path)
        result = fmt.format([v1, v2])
        assert "UseCase1" in result
        assert "UseCase2" in result

    def test_multiple_categories_in_output(self, tmp_path: Path) -> None:
        v1 = make_violation(repositories_used=["_chat_repo"])
        v2 = make_violation(repositories_used=["_user_repo", "_api_key_repo"])
        fmt = UowViolationsFormatter(project_root=tmp_path)
        result = fmt.format([v1, v2])
        assert "_chat_repo" in result
        assert "_user_repo" in result
        assert "_api_key_repo" in result
