"""Tests for Unit of Work pattern checker."""

import ast
from pathlib import Path

import pytest

from scripts.packages.architecture_checker.checkers.unit_of_work_checker import (
    UnitOfWorkChecker,
)


@pytest.fixture
def project_root(tmp_path: Path) -> Path:
    """Create a temporary project root directory."""
    return tmp_path


class TestUnitOfWorkChecker:
    """Tests for UnitOfWorkChecker."""

    def test_violation_multiple_repos_without_uow(self, project_root: Path) -> None:
        """Test detection of multiple repos used without UoW."""
        code = """
class CreateUserUseCase:
    def __init__(self, user_repository, api_key_repository):
        self._user_repository = user_repository
        self._api_key_repository = api_key_repository

    async def execute(self, request):
        user = await self._user_repository.create_user(...)
        api_key = await self._api_key_repository.create_key(...)
        return user
"""
        tree = ast.parse(code)
        checker = UnitOfWorkChecker(project_root)
        checker.check_file(project_root / "test.py", tree)

        violations = checker.get_violations()
        assert len(violations) == 1
        assert violations[0].class_name == "CreateUserUseCase"
        assert violations[0].method_name == "execute"
        assert len(violations[0].repositories_used) == 2
        assert "_api_key_repository" in violations[0].repositories_used
        assert "_user_repository" in violations[0].repositories_used

    def test_no_violation_with_uow_async_with(self, project_root: Path) -> None:
        """Test no violation when UoW is used with async with."""
        code = """
class CreateUserUseCase:
    def __init__(self, unit_of_work):
        self._uow = unit_of_work

    async def execute(self, request):
        async with self._uow:
            user = await self._uow.user.create_user(...)
            api_key = await self._uow.api_key.create_key(...)
            await self._uow.commit()
        return user
"""
        tree = ast.parse(code)
        checker = UnitOfWorkChecker(project_root)
        checker.check_file(project_root / "test.py", tree)

        violations = checker.get_violations()
        assert len(violations) == 0
        assert checker.usecases_with_uow == 1

    def test_no_violation_with_uow_commit_call(self, project_root: Path) -> None:
        """Test no violation when UoW commit is called."""
        code = """
class CreateUserUseCase:
    def __init__(self, unit_of_work):
        self._uow = unit_of_work

    async def execute(self, request):
        user = await self._uow.user.create_user(...)
        api_key = await self._uow.api_key.create_key(...)
        await self._uow.commit()
        return user
"""
        tree = ast.parse(code)
        checker = UnitOfWorkChecker(project_root)
        checker.check_file(project_root / "test.py", tree)

        violations = checker.get_violations()
        assert len(violations) == 0

    def test_no_violation_single_repository(self, project_root: Path) -> None:
        """Test no violation when only one repository is used."""
        code = """
class GetUserUseCase:
    def __init__(self, user_repository):
        self._user_repository = user_repository

    async def execute(self, request):
        user = await self._user_repository.get_user(...)
        return user
"""
        tree = ast.parse(code)
        checker = UnitOfWorkChecker(project_root)
        checker.check_file(project_root / "test.py", tree)

        violations = checker.get_violations()
        assert len(violations) == 0

    def test_statistics_tracking(self, project_root: Path) -> None:
        """Test that statistics are correctly tracked."""
        code = """
class UseCase1:
    def __init__(self, user_repository):
        self._user_repository = user_repository

    async def execute(self, request):
        return await self._user_repository.get_user(...)

class UseCase2:
    def __init__(self, unit_of_work):
        self._uow = unit_of_work

    async def execute(self, request):
        async with self._uow:
            user = await self._uow.user.create_user(...)
            key = await self._uow.api_key.create_key(...)
            await self._uow.commit()
        return user

class UseCase3:
    def __init__(self, user_repo, chat_repo):
        self._user_repository = user_repo
        self._chat_repository = chat_repo

    async def execute(self, request):
        user = await self._user_repository.get_user(...)
        chat = await self._chat_repository.get_chat(...)
        return (user, chat)
"""
        tree = ast.parse(code)
        checker = UnitOfWorkChecker(project_root)
        checker.check_file(project_root / "test.py", tree)

        assert checker.total_usecases_checked == 3
        assert checker.usecases_with_multiple_repos == 2  # UseCase2 and UseCase3
        assert checker.usecases_with_uow == 1  # Only UseCase2
        violations = checker.get_violations()
        assert len(violations) == 1  # Only UseCase3 violates

    def test_non_usecase_class_ignored(self, project_root: Path) -> None:
        """Test that non-UseCase classes are ignored."""
        code = """
class SomeService:
    def __init__(self, repo1, repo2):
        self._repo1 = repo1
        self._repo2 = repo2

    async def execute(self, request):
        await self._repo1.do_something()
        await self._repo2.do_something()
"""
        tree = ast.parse(code)
        checker = UnitOfWorkChecker(project_root)
        checker.check_file(project_root / "test.py", tree)

        violations = checker.get_violations()
        assert len(violations) == 0
        assert checker.total_usecases_checked == 0

    def test_usecase_without_execute_method(self, project_root: Path) -> None:
        """Test that UseCases without execute method are handled."""
        code = """
class MyUseCase:
    def __init__(self, user_repository):
        self._user_repository = user_repository

    async def run(self, request):
        return await self._user_repository.get_user(...)
"""
        tree = ast.parse(code)
        checker = UnitOfWorkChecker(project_root)
        checker.check_file(project_root / "test.py", tree)

        violations = checker.get_violations()
        assert len(violations) == 0

    def test_uow_usage_via_property(self, project_root: Path) -> None:
        """Test detection of UoW via property access (uow.chat, uow.user)."""
        code = """
class CreateDataUseCase:
    def __init__(self, unit_of_work):
        self.uow = unit_of_work

    async def execute(self, request):
        user = await self.uow.user.create_user(...)
        chat = await self.uow.chat.create_chat(...)
        return (user, chat)
"""
        tree = ast.parse(code)
        checker = UnitOfWorkChecker(project_root)
        checker.check_file(project_root / "test.py", tree)

        violations = checker.get_violations()
        assert len(violations) == 0

    def test_repository_attribute_detection(self, project_root: Path) -> None:
        """Test that repository attributes are correctly detected."""
        code = """
class MultiRepoUseCase:
    def __init__(self, user_repository, chat_repository, api_key_repository):
        self._user_repository = user_repository
        self._chat_repository = chat_repository
        self._api_key_repository = api_key_repository

    async def execute(self, request):
        user = await self._user_repository.get_user(...)
        chat = await self._chat_repository.get_chat(...)
        key = await self._api_key_repository.create_key(...)
        return (user, chat, key)
"""
        tree = ast.parse(code)
        checker = UnitOfWorkChecker(project_root)
        checker.check_file(project_root / "test.py", tree)

        violations = checker.get_violations()
        assert len(violations) == 1
        assert len(violations[0].repositories_used) == 3
        assert "_api_key_repository" in violations[0].repositories_used
        assert "_chat_repository" in violations[0].repositories_used
        assert "_user_repository" in violations[0].repositories_used

    def test_multiple_files_accumulate_statistics(self, project_root: Path) -> None:
        """Test that statistics from multiple files accumulate."""
        code1 = """
class UseCase1:
    def __init__(self, user_repository):
        self._user_repository = user_repository

    async def execute(self, request):
        return await self._user_repository.get_user(...)
"""
        code2 = """
class UseCase2:
    def __init__(self, uow):
        self._uow = uow

    async def execute(self, request):
        async with self._uow:
            user = await self._uow.user.create_user(...)
            key = await self._uow.api_key.create_key(...)
            await self._uow.commit()
        return user
"""
        checker = UnitOfWorkChecker(project_root)
        checker.check_file(project_root / "file1.py", ast.parse(code1))
        checker.check_file(project_root / "file2.py", ast.parse(code2))

        assert checker.total_usecases_checked == 2
        assert checker.usecases_with_multiple_repos == 1
        assert checker.usecases_with_uow == 1
        violations = checker.get_violations()
        assert len(violations) == 0

    def test_empty_file(self, project_root: Path) -> None:
        """Test that empty files don't cause errors."""
        code = ""
        tree = ast.parse(code)
        checker = UnitOfWorkChecker(project_root)
        checker.check_file(project_root / "test.py", tree)

        violations = checker.get_violations()
        assert len(violations) == 0
        assert checker.total_usecases_checked == 0

    def test_file_with_no_classes(self, project_root: Path) -> None:
        """Test that files with no classes don't cause errors."""
        code = """
def some_function():
    pass

VALUE = 42
"""
        tree = ast.parse(code)
        checker = UnitOfWorkChecker(project_root)
        checker.check_file(project_root / "test.py", tree)

        violations = checker.get_violations()
        assert len(violations) == 0

    def test_repository_used_but_not_called(self, project_root: Path) -> None:
        """Test that repository attributes are only counted when methods are called."""
        code = """
class MyUseCase:
    def __init__(self, user_repository, chat_repository):
        self._user_repository = user_repository
        self._chat_repository = chat_repository

    async def execute(self, request):
        # Only reading attributes, not calling methods
        repo_name = self._user_repository.name
        return repo_name
"""
        tree = ast.parse(code)
        checker = UnitOfWorkChecker(project_root)
        checker.check_file(project_root / "test.py", tree)

        violations = checker.get_violations()
        # Should not detect violation because no repository methods are called
        assert len(violations) == 0

    def test_violation_setting_query_command_pattern(self, project_root: Path) -> None:
        """Test detection of query/command pattern without UoW (like UpdateUserSettingUseCase)."""
        code = """
class UpdateUserSettingUseCase:
    def __init__(self, setting_query, setting_command):
        self._setting_query = setting_query
        self._setting_command = setting_command

    async def execute(self, request):
        setting = await self._setting_query.get_by_user_id(...)
        updated_setting = await self._setting_command.upsert(setting)
        return updated_setting
"""
        tree = ast.parse(code)
        checker = UnitOfWorkChecker(project_root)
        checker.check_file(project_root / "test.py", tree)

        violations = checker.get_violations()
        assert len(violations) == 1
        assert violations[0].class_name == "UpdateUserSettingUseCase"
        assert "_setting_query" in violations[0].repositories_used
        assert "_setting_command" in violations[0].repositories_used

    def test_violation_single_repo_with_write_operation(self, project_root: Path) -> None:
        """Test detection of single repository with write operation (like UpdateSystemConfigUseCase)."""
        code = """
class UpdateSystemConfigUseCase:
    def __init__(self, repository):
        self._repository = repository

    async def execute(self, request):
        try:
            updated_config = await self._repository.upsert(config)
            return updated_config
        except Exception as exc:
            raise exc
"""
        tree = ast.parse(code)
        checker = UnitOfWorkChecker(project_root)
        checker.check_file(project_root / "test.py", tree)

        violations = checker.get_violations()
        assert len(violations) == 1
        assert violations[0].class_name == "UpdateSystemConfigUseCase"
        assert "_repository" in violations[0].repositories_used
        assert "write operations" in violations[0].reason

    def test_no_violation_single_repo_read_only(self, project_root: Path) -> None:
        """Test no violation for single repository with read-only operations."""
        code = """
class GetUserUseCase:
    def __init__(self, user_repository):
        self._user_repository = user_repository

    async def execute(self, request):
        user = await self._user_repository.get_user(...)
        return user
"""
        tree = ast.parse(code)
        checker = UnitOfWorkChecker(project_root)
        checker.check_file(project_root / "test.py", tree)

        violations = checker.get_violations()
        assert len(violations) == 0

    def test_violation_with_dao_pattern(self, project_root: Path) -> None:
        """Test detection of DAO pattern attributes without UoW."""
        code = """
class UpdateUserUseCase:
    def __init__(self, user_dao):
        self._user_dao = user_dao

    async def execute(self, request):
        updated = await self._user_dao.save(user)
        return updated
"""
        tree = ast.parse(code)
        checker = UnitOfWorkChecker(project_root)
        checker.check_file(project_root / "test.py", tree)

        violations = checker.get_violations()
        assert len(violations) == 1
        assert "_user_dao" in violations[0].repositories_used

    def test_violation_with_store_pattern(self, project_root: Path) -> None:
        """Test detection of store pattern attributes without UoW."""
        code = """
class CreateItemUseCase:
    def __init__(self, item_store):
        self._item_store = item_store

    async def execute(self, request):
        item = await self._item_store.create(data)
        return item
"""
        tree = ast.parse(code)
        checker = UnitOfWorkChecker(project_root)
        checker.check_file(project_root / "test.py", tree)

        violations = checker.get_violations()
        assert len(violations) == 1
        assert "_item_store" in violations[0].repositories_used

    def test_write_methods_detection(self, project_root: Path) -> None:
        """Test detection of various write method names."""
        write_methods = ["upsert", "save", "update", "delete", "create", "remove", "insert", "add"]

        for method in write_methods:
            code = f"""
class MyUseCase:
    def __init__(self, repository):
        self._repository = repository

    async def execute(self, request):
        result = await self._repository.{method}(data)
        return result
"""
            tree = ast.parse(code)
            checker = UnitOfWorkChecker(project_root)
            checker.check_file(project_root / "test.py", tree)

            violations = checker.get_violations()
            assert len(violations) == 1, f"Method '{method}' should be detected as write operation"
            assert "_repository" in violations[0].repositories_used
