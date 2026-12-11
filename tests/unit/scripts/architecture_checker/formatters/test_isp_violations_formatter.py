"""Tests for IspViolationsFormatter."""

from pathlib import Path
from unittest.mock import MagicMock

from scripts.packages.architecture_checker.formatters.isp_violations_formatter import IspViolationsFormatter
from scripts.packages.architecture_checker.models.violations import InterfaceSegregationViolation


def make_violation(
    interface_name: str,
    usecase_class: str = "SomeUseCase",
    total_methods: int = 10,
    used_methods: list[str] | None = None,
    is_excluded: bool = False,
    file_path: Path | None = None,
) -> InterfaceSegregationViolation:
    return InterfaceSegregationViolation(
        file_path=file_path or Path("/project/usecase/some_usecase.py"),
        usecase_class=usecase_class,
        interface_name=interface_name,
        total_methods=total_methods,
        used_methods=used_methods or ["get"],
        reason="Low usage",
        is_excluded=is_excluded,
    )


def make_checker(
    threshold: float = 50.0,
    interfaces: dict[str, list[str]] | None = None,
    usecase_usages: dict[str, list[float]] | None = None,
    service_usages: dict[str, list[float]] | None = None,
) -> MagicMock:
    checker = MagicMock()
    checker.isp_threshold = threshold
    checker.repository_interfaces = interfaces or {}
    checker.usecase_usages = usecase_usages or {}
    checker.service_usages = service_usages or {}
    return checker


class TestIspViolationsFormatterNoChecker:
    def test_isp_checker_none_returns_not_enabled(self, tmp_path: Path) -> None:
        fmt = IspViolationsFormatter(project_root=tmp_path)
        result = fmt.format([], None)
        assert "ISP check not enabled." in result
        assert "INTERFACE SEGREGATION PRINCIPLE ANALYSIS" in result


class TestIspViolationsFormatterStatus:
    def test_no_usage_status(self, tmp_path: Path) -> None:
        checker = make_checker(interfaces={"UserRepo": ["get", "save"]})
        fmt = IspViolationsFormatter(project_root=tmp_path)
        result = fmt.format([], checker)
        # Rich may wrap "No usage" across lines in narrow cells
        assert "⚪" in result
        assert "usage" in result.lower()

    def test_healthy_status_when_no_violations(self, tmp_path: Path) -> None:
        checker = make_checker(
            interfaces={"UserRepo": ["get", "save"]},
            usecase_usages={"UserRepo": [100.0]},
        )
        fmt = IspViolationsFormatter(project_root=tmp_path)
        result = fmt.format([], checker)
        # Rich may wrap "Healthy" across lines in narrow cells
        assert "✅" in result or "ealthy" in result

    def test_excluded_status_when_all_violations_excluded(self, tmp_path: Path) -> None:
        checker = make_checker(
            interfaces={"UserRepo": ["get", "save"]},
            usecase_usages={"UserRepo": [10.0]},
        )
        excluded_v = make_violation("UserRepo", is_excluded=True)
        fmt = IspViolationsFormatter(project_root=tmp_path)
        result = fmt.format([excluded_v], checker)
        assert "Excluded" in result

    def test_violation_count_shown_when_violations_exist(self, tmp_path: Path) -> None:
        checker = make_checker(
            interfaces={"UserRepo": ["get", "save", "delete", "list", "count"]},
            usecase_usages={"UserRepo": [20.0]},
        )
        v = make_violation("UserRepo", used_methods=["get"])
        fmt = IspViolationsFormatter(project_root=tmp_path)
        result = fmt.format([v], checker)
        assert "1" in result

    def test_unknown_interface_in_violation_added_to_data(self, tmp_path: Path) -> None:
        checker = make_checker(interfaces={})
        v = make_violation("UnknownRepo", used_methods=["get"])
        fmt = IspViolationsFormatter(project_root=tmp_path)
        result = fmt.format([v], checker)
        assert "UnknownRepo" in result


class TestIspViolationsFormatterDetailedAndExcluded:
    def test_detailed_violations_shown_for_non_excluded(self, tmp_path: Path) -> None:
        checker = make_checker(
            interfaces={"UserRepo": ["get", "save", "delete", "list", "count"]},
            usecase_usages={"UserRepo": [20.0]},
        )
        v = make_violation(
            "UserRepo",
            total_methods=5,
            used_methods=["get"],
            file_path=tmp_path / "usecase" / "my_usecase.py",
        )
        fmt = IspViolationsFormatter(project_root=tmp_path)
        result = fmt.format([v], checker)
        assert "DETAILED VIOLATIONS" in result
        assert "UserRepo" in result

    def test_excluded_violations_shown_in_excluded_section(self, tmp_path: Path) -> None:
        checker = make_checker(
            interfaces={"UserRepo": ["get", "save"]},
            usecase_usages={"UserRepo": [10.0]},
        )
        ex = make_violation("UserRepo", is_excluded=True)
        fmt = IspViolationsFormatter(project_root=tmp_path)
        result = fmt.format([ex], checker)
        assert "Excluded ISP Violations" in result

    def test_both_detailed_and_excluded_shown_together(self, tmp_path: Path) -> None:
        checker = make_checker(
            interfaces={"UserRepo": ["get", "save", "delete", "list", "count"]},
            usecase_usages={"UserRepo": [20.0]},
        )
        v = make_violation("UserRepo", usecase_class="ActiveUseCase", used_methods=["get"])
        ex = make_violation("UserRepo", usecase_class="ExcludedUseCase", is_excluded=True)
        fmt = IspViolationsFormatter(project_root=tmp_path)
        result = fmt.format([v, ex], checker)
        assert "DETAILED VIOLATIONS" in result
        assert "Excluded ISP Violations" in result

    def test_guidance_shown_when_non_excluded_violations_exist(self, tmp_path: Path) -> None:
        checker = make_checker(
            interfaces={"UserRepo": ["get", "save", "delete", "list", "count"]},
            usecase_usages={"UserRepo": [20.0]},
        )
        v = make_violation("UserRepo", used_methods=["get"])
        fmt = IspViolationsFormatter(project_root=tmp_path)
        result = fmt.format([v], checker)
        assert "Interface Segregation Principle Guidance:" in result

    def test_no_guidance_when_only_excluded_violations(self, tmp_path: Path) -> None:
        checker = make_checker(
            interfaces={"UserRepo": ["get", "save"]},
            usecase_usages={"UserRepo": [10.0]},
        )
        ex = make_violation("UserRepo", is_excluded=True)
        fmt = IspViolationsFormatter(project_root=tmp_path)
        result = fmt.format([ex], checker)
        assert "Interface Segregation Principle Guidance:" not in result

    def test_relative_path_in_detailed_violations(self, tmp_path: Path) -> None:
        file_path = tmp_path / "usecase" / "my_usecase.py"
        file_path.parent.mkdir(parents=True)
        file_path.touch()
        checker = make_checker(
            interfaces={"Repo": ["a", "b", "c", "d", "e"]},
            usecase_usages={"Repo": [20.0]},
        )
        v = make_violation("Repo", total_methods=5, used_methods=["a"], file_path=file_path)
        fmt = IspViolationsFormatter(project_root=tmp_path)
        result = fmt.format([v], checker)
        assert "my_usecase.py" in result
        assert str(tmp_path) not in result
