"""Tests for check_api_key_owner_scope script."""

from pathlib import Path

from scripts.lint.py.architecture.check_api_key_owner_scope import run_check


def _write_usecase_file(tmp_path: Path, content: str) -> None:
    target_dir = tmp_path / "filomesa" / "usecase" / "api_key"
    target_dir.mkdir(parents=True, exist_ok=True)
    (target_dir / "sample.py").write_text(content, encoding="utf-8")


def _write_domain_service_file(tmp_path: Path, content: str) -> None:
    target_dir = tmp_path / "filomesa" / "domain" / "services"
    target_dir.mkdir(parents=True, exist_ok=True)
    (target_dir / "api_key_domain_service.py").write_text(content, encoding="utf-8")


def test_flags_raw_lookup_without_owner_guard_in_usecase(tmp_path: Path) -> None:
    _write_usecase_file(
        tmp_path,
        """
class Sample:
    async def execute(self, request):
        return await self._uow.api_key.get_api_key_by_id(request.api_key_id)
""",
    )

    violations = run_check(tmp_path)
    assert len(violations) == 1
    assert "get_api_key_by_id" in violations[0].message


def test_allows_lookup_with_owner_guard_in_usecase(tmp_path: Path) -> None:
    _write_usecase_file(
        tmp_path,
        """
class Sample:
    async def execute(self, request):
        return await self._uow.api_key.get_api_key_by_owner(request.user_id, request.api_key_id)
""",
    )

    assert run_check(tmp_path) == []


def test_flags_raw_lookup_without_owner_guard_in_domain_service(tmp_path: Path) -> None:
    _write_domain_service_file(
        tmp_path,
        """
class ApiKeyDomainService:
    async def some_method(self, api_key_id, user_id):
        return await self._repository.get_api_key_by_id(api_key_id)
""",
    )

    violations = run_check(tmp_path)
    assert len(violations) == 1
    assert "get_api_key_by_id" in violations[0].message


def test_allows_lookup_with_owner_guard_in_domain_service(tmp_path: Path) -> None:
    _write_domain_service_file(
        tmp_path,
        """
class ApiKeyDomainService:
    async def deactivate_api_key(self, api_key_id, user_id):
        domain_key = await self._repository.get_api_key_by_owner(user_id, api_key_id)
        if not domain_key:
            return False
        return await self._repository.deactivate_api_key_by_owner(user_id, api_key_id)
""",
    )

    assert run_check(tmp_path) == []


def test_ignore_comment_suppresses_violation(tmp_path: Path) -> None:
    _write_usecase_file(
        tmp_path,
        """
class Sample:
    # lint-ignore: api-key-owner-scope - reviewed admin lookup
    async def execute(self, request):
        return await self._uow.api_key.get_api_key_by_id(request.api_key_id)
""",
    )

    assert run_check(tmp_path) == []
