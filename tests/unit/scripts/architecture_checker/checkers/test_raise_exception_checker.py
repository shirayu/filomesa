"""Tests for RaiseExceptionChecker."""

import ast
import json
from pathlib import Path
from textwrap import dedent

from scripts.packages.architecture_checker.checkers.raise_exception_checker import RaiseExceptionChecker
from scripts.packages.architecture_checker.models.config import ExceptionRuleConfig, RaiseCheckerConfig


class TestRaiseExceptionChecker:
    """Unit tests covering raise exception analysis."""

    def _parse(self, tmp_path: Path, source: str, filename: str = "module.py") -> tuple[Path, ast.AST, str]:
        file_path = tmp_path / filename
        file_path.parent.mkdir(parents=True, exist_ok=True)
        file_path.write_text(dedent(source))
        content = file_path.read_text()
        tree = ast.parse(content, filename=str(file_path))
        return file_path, tree, content

    def _load_committed_raise_config(self) -> RaiseCheckerConfig:
        raw = json.loads(Path("config/backend/raise.json").read_text(encoding="utf-8"))
        return RaiseCheckerConfig(**raw)

    def test_app_exception_is_allowed(self, tmp_path: Path) -> None:
        file_path, tree, content = self._parse(
            tmp_path,
            """
            from filomesa.domain.errors.exceptions import AppException

            def handler():
                raise AppException  # noqa: TRY003
            """,
        )

        checker = RaiseExceptionChecker(tmp_path, RaiseCheckerConfig(enforce_app_exception=True))
        checker.check_file(file_path, tree, content)

        assert checker.get_violations() == []

    def test_value_error_without_rule_is_reported(self, tmp_path: Path) -> None:
        file_path, tree, content = self._parse(
            tmp_path,
            """
            def handler():
                raise ValueError("boom")
            """,
        )

        checker = RaiseExceptionChecker(tmp_path, RaiseCheckerConfig(enforce_app_exception=True))
        checker.check_file(file_path, tree, content)

        violations = checker.get_violations()
        assert len(violations) == 1
        assert violations[0].exception_type == "ValueError"
        assert "AppException" in violations[0].reason

    def test_value_error_allowed_in_pydantic_validator(self, tmp_path: Path) -> None:
        file_path, tree, content = self._parse(
            tmp_path,
            """
            from pydantic import BaseModel, field_validator

            class Sample(BaseModel):
                name: str

                @field_validator("name")
                @classmethod
                def validate_name(cls, value: str) -> str:
                    raise ValueError("invalid")
            """,
        )

        config = RaiseCheckerConfig(
            rules=[
                ExceptionRuleConfig(
                    allowed_exceptions=["ValueError"],
                    locations=[str(file_path)],
                    contexts=["pydantic_validator"],
                )
            ]
        )
        checker = RaiseExceptionChecker(tmp_path, config)
        checker.check_file(file_path, tree, content)

        assert checker.get_violations() == []

    def test_variable_reraises_are_ignored(self, tmp_path: Path) -> None:
        file_path, tree, content = self._parse(
            tmp_path,
            """
            def handler():
                try:
                    raise RuntimeError("boom")
                except RuntimeError as exc:
                    raise exc
            """,
        )

        checker = RaiseExceptionChecker(tmp_path, RaiseCheckerConfig(enforce_app_exception=True))
        checker.check_file(file_path, tree, content)

        violations = checker.get_violations()
        assert len(violations) == 1
        assert violations[0].exception_type == "RuntimeError"

    def test_no_check_when_enforce_false_and_no_rules(self, tmp_path: Path) -> None:
        file_path, tree, content = self._parse(
            tmp_path,
            """
            def handler():
                raise ValueError("boom")
            """,
        )

        checker = RaiseExceptionChecker(tmp_path, RaiseCheckerConfig(enforce_app_exception=False))
        checker.check_file(file_path, tree, content)

        assert checker.get_violations() == []

    def test_attribute_exception_type_reported(self, tmp_path: Path) -> None:
        file_path, tree, content = self._parse(
            tmp_path,
            """
            import http
            def handler():
                raise http.BadRequest("msg")
            """,
        )

        checker = RaiseExceptionChecker(tmp_path, RaiseCheckerConfig(enforce_app_exception=True))
        checker.check_file(file_path, tree, content)

        violations = checker.get_violations()
        assert len(violations) == 1
        assert violations[0].exception_type == "BadRequest"

    def test_lowercase_name_raise_is_ignored(self, tmp_path: Path) -> None:
        file_path, tree, content = self._parse(
            tmp_path,
            """
            def handler():
                raise exc
            """,
        )

        checker = RaiseExceptionChecker(tmp_path, RaiseCheckerConfig(enforce_app_exception=True))
        checker.check_file(file_path, tree, content)

        assert checker.get_violations() == []

    def test_bare_raise_is_ignored(self, tmp_path: Path) -> None:
        file_path, tree, content = self._parse(
            tmp_path,
            """
            def handler():
                try:
                    pass
                except Exception:
                    raise
            """,
        )

        checker = RaiseExceptionChecker(tmp_path, RaiseCheckerConfig(enforce_app_exception=True))
        checker.check_file(file_path, tree, content)

        assert checker.get_violations() == []

    def test_pydantic_validator_via_attribute_decorator(self, tmp_path: Path) -> None:
        file_path, tree, content = self._parse(
            tmp_path,
            """
            import pydantic

            class Sample:
                @pydantic.field_validator("name")
                @classmethod
                def validate_name(cls, value: str) -> str:
                    raise ValueError("invalid")
            """,
        )

        config = RaiseCheckerConfig(
            rules=[
                ExceptionRuleConfig(
                    allowed_exceptions=["ValueError"],
                    locations=[str(file_path)],
                    contexts=["pydantic_validator"],
                )
            ]
        )
        checker = RaiseExceptionChecker(tmp_path, config)
        checker.check_file(file_path, tree, content)

        assert checker.get_violations() == []

    def test_committed_config_allows_representative_exception_rules(self, tmp_path: Path) -> None:
        config = self._load_committed_raise_config()
        checker = RaiseExceptionChecker(tmp_path, config)

        allowed_cases = [
            (
                "filomesa/domain/value_objects/sample.py",
                """
                from pydantic import BaseModel, field_validator

                class Sample(BaseModel):
                    name: str

                    @field_validator("name")
                    @classmethod
                    def validate_name(cls, value: str) -> str:
                        raise ValueError("invalid")
                """,
            ),
            (
                "filomesa/infrastructure/config/settings.py",
                """
                def load_secret(value: str) -> str:
                    raise ValueError("invalid secret")
                """,
            ),
            (
                "filomesa/infrastructure/server/static_files.py",
                """
                from fastapi import HTTPException

                def serve_static_file() -> None:
                    raise HTTPException(status_code=404, detail="missing")
                """,
            ),
        ]

        for filename, source in allowed_cases:
            file_path, tree, content = self._parse(tmp_path, source, filename)
            checker.check_file(file_path, tree, content)

        assert checker.get_violations() == []

    def test_committed_config_does_not_allow_representative_rules_outside_scope(self, tmp_path: Path) -> None:
        config = self._load_committed_raise_config()
        checker = RaiseExceptionChecker(tmp_path, config)

        blocked_cases = [
            (
                "filomesa/domain/value_objects/sample.py",
                """
                def build_sample() -> None:
                    raise ValueError("outside validator")
                """,
            ),
            (
                "filomesa/usecase/config/settings.py",
                """
                def load_secret(value: str) -> str:
                    raise ValueError("wrong layer")
                """,
            ),
            (
                "filomesa/infrastructure/server/other.py",
                """
                from fastapi import HTTPException

                def serve_static_file() -> None:
                    raise HTTPException(status_code=404, detail="missing")
                """,
            ),
        ]

        for filename, source in blocked_cases:
            file_path, tree, content = self._parse(tmp_path, source, filename)
            checker.check_file(file_path, tree, content)

        violations = checker.get_violations()
        assert [violation.exception_type for violation in violations] == [
            "ValueError",
            "ValueError",
            "HTTPException",
        ]

    def test_rule_does_not_match_different_file(self, tmp_path: Path) -> None:
        file_path, tree, content = self._parse(
            tmp_path,
            """
            def handler():
                raise ValueError("bad")
            """,
        )

        config = RaiseCheckerConfig(
            enforce_app_exception=True,
            rules=[
                ExceptionRuleConfig(
                    allowed_exceptions=["ValueError"],
                    locations=["**/other_file.py"],
                )
            ],
        )
        checker = RaiseExceptionChecker(tmp_path, config)
        checker.check_file(file_path, tree, content)

        violations = checker.get_violations()
        assert len(violations) == 1

    def test_pydantic_context_violation_reason_message(self, tmp_path: Path) -> None:
        file_path, tree, content = self._parse(
            tmp_path,
            """
            from pydantic import BaseModel, field_validator

            class Sample(BaseModel):
                name: str

                @field_validator("name")
                @classmethod
                def validate_name(cls, value: str) -> str:
                    raise ValueError("bad")
            """,
        )

        checker = RaiseExceptionChecker(tmp_path, RaiseCheckerConfig(enforce_app_exception=True))
        checker.check_file(file_path, tree, content)

        violations = checker.get_violations()
        assert len(violations) == 1
        assert "pydantic" in violations[0].reason.lower() or "Pydantic" in violations[0].reason

    def test_multiple_violations_collected(self, tmp_path: Path) -> None:
        file_path, tree, content = self._parse(
            tmp_path,
            """
            def fn1():
                raise ValueError("a")

            def fn2():
                raise TypeError("b")
            """,
        )

        checker = RaiseExceptionChecker(tmp_path, RaiseCheckerConfig(enforce_app_exception=True))
        checker.check_file(file_path, tree, content)

        violations = checker.get_violations()
        assert len(violations) == 2
        types = {v.exception_type for v in violations}
        assert types == {"ValueError", "TypeError"}

    def test_lowercase_attribute_exc_is_ignored(self, tmp_path: Path) -> None:
        file_path, tree, content = self._parse(
            tmp_path,
            """
            import module
            def handler():
                raise module.badError("msg")
            """,
        )

        checker = RaiseExceptionChecker(tmp_path, RaiseCheckerConfig(enforce_app_exception=True))
        checker.check_file(file_path, tree, content)

        assert checker.get_violations() == []
