"""Tests for transaction pattern checker."""

import ast
from pathlib import Path

import pytest

from scripts.packages.architecture_checker.checkers.transaction_checker import (
    TransactionPatternChecker,
)


@pytest.fixture
def project_root(tmp_path: Path) -> Path:
    """Create a temporary project root directory."""
    return tmp_path


class TestTransactionPatternChecker:
    """Tests for TransactionPatternChecker."""

    def test_async_commit_violation(self, project_root: Path) -> None:
        """Test detection of await self._db.commit() in repositories."""
        code = """
async def save_user(self, user: User) -> None:
    self._db.add(user)
    await self._db.commit()
"""
        tree = ast.parse(code)
        checker = TransactionPatternChecker(project_root)
        checker.check_file(project_root / "test.py", tree, code)

        violations = checker.get_violations()
        assert len(violations) == 1
        assert violations[0].method == "commit"
        assert violations[0].line_num == 4  # Line number in the code string
        assert "commit()" in violations[0].code

    def test_async_rollback_violation(self, project_root: Path) -> None:
        """Test detection of await self._db.rollback() in repositories."""
        code = """
async def save_user(self, user: User) -> None:
    try:
        self._db.add(user)
    except Exception:
        await self._db.rollback()
"""
        tree = ast.parse(code)
        checker = TransactionPatternChecker(project_root)
        checker.check_file(project_root / "test.py", tree, code)

        violations = checker.get_violations()
        assert len(violations) == 1
        assert violations[0].method == "rollback"

    def test_sync_commit_violation(self, project_root: Path) -> None:
        """Test detection of self._db.commit() in synchronous methods."""
        code = """
def save_user(self, user: User) -> None:
    self._db.add(user)
    self._db.commit()
"""
        tree = ast.parse(code)
        checker = TransactionPatternChecker(project_root)
        checker.check_file(project_root / "test.py", tree, code)

        violations = checker.get_violations()
        assert len(violations) == 1
        assert violations[0].method == "commit"

    def test_flush_allowed(self, project_root: Path) -> None:
        """Test that flush() is allowed in repositories."""
        code = """
async def save_user(self, user: User) -> None:
    self._db.add(user)
    await self._db.flush()
"""
        tree = ast.parse(code)
        checker = TransactionPatternChecker(project_root)
        checker.check_file(project_root / "test.py", tree, code)

        violations = checker.get_violations()
        assert len(violations) == 0

    def test_std_stream_flush_ignored(self, project_root: Path) -> None:
        """Test that stdout/stderr flush is ignored."""
        code = """
import sys

def log(self) -> None:
    sys.stdout.flush()
    sys.stderr.flush()
"""
        tree = ast.parse(code)
        checker = TransactionPatternChecker(project_root)
        checker.check_file(project_root / "test.py", tree, code)

        violations = checker.get_violations()
        assert len(violations) == 0

    def test_session_commit_violation(self, project_root: Path) -> None:
        """Test detection of self._session.commit()."""
        code = """
async def save_user(self, user: User) -> None:
    self._session.add(user)
    await self._session.commit()
"""
        tree = ast.parse(code)
        checker = TransactionPatternChecker(project_root)
        checker.check_file(project_root / "test.py", tree, code)

        violations = checker.get_violations()
        assert len(violations) == 1
        assert violations[0].method == "commit"

    def test_multiple_violations(self, project_root: Path) -> None:
        """Test detection of multiple violations in one file."""
        code = """
async def save_user(self, user: User) -> None:
    self._db.add(user)
    await self._db.commit()

async def delete_user(self, user_id: str) -> None:
    try:
        await self._db.delete(user_id)
        await self._db.commit()
    except Exception:
        await self._db.rollback()
"""
        tree = ast.parse(code)
        checker = TransactionPatternChecker(project_root)
        checker.check_file(project_root / "test.py", tree, code)

        violations = checker.get_violations()
        assert len(violations) == 3
        assert any(v.method == "commit" for v in violations)
        assert any(v.method == "rollback" for v in violations)

    def test_no_violations_for_proper_repository(self, project_root: Path) -> None:
        """Test that properly written repositories have no violations."""
        code = """
async def save_user(self, user: User) -> None:
    self._db.add(user)
    await self._db.flush()

async def get_user(self, user_id: str) -> User | None:
    result = await self._db.execute(select(User).where(User.id == user_id))
    return result.scalar_one_or_none()
"""
        tree = ast.parse(code)
        checker = TransactionPatternChecker(project_root)
        checker.check_file(project_root / "test.py", tree, code)

        violations = checker.get_violations()
        assert len(violations) == 0

    def test_other_commit_methods_not_flagged(self, project_root: Path) -> None:
        """Test that commit methods on other objects are not flagged."""
        code = """
async def save_user(self, user: User) -> None:
    transaction.commit()  # This is OK - not self._db or self._session
"""
        tree = ast.parse(code)
        checker = TransactionPatternChecker(project_root)
        checker.check_file(project_root / "test.py", tree, code)

        violations = checker.get_violations()
        assert len(violations) == 0

    def test_commit_on_different_object(self, project_root: Path) -> None:
        """Test that commit on objects other than _db/_session are not flagged."""
        code = """
async def save_user(self, user: User) -> None:
    external_service.commit()
"""
        tree = ast.parse(code)
        checker = TransactionPatternChecker(project_root)
        checker.check_file(project_root / "test.py", tree, code)

        violations = checker.get_violations()
        assert len(violations) == 0

    def test_violation_code_capture(self, project_root: Path) -> None:
        """Test that violation code is correctly captured."""
        code = """
async def save_user(self, user: User) -> None:
    await self._db.commit()
"""
        tree = ast.parse(code)
        checker = TransactionPatternChecker(project_root)
        checker.check_file(project_root / "test.py", tree, code)

        violations = checker.get_violations()
        assert len(violations) == 1
        assert "await self._db.commit()" in violations[0].code

    def test_nested_function_violations(self, project_root: Path) -> None:
        """Test detection of violations in nested functions."""
        code = """
async def outer_function(self) -> None:
    async def inner_function():
        await self._db.commit()
    await inner_function()
"""
        tree = ast.parse(code)
        checker = TransactionPatternChecker(project_root)
        checker.check_file(project_root / "test.py", tree, code)

        violations = checker.get_violations()
        # May detect multiple times due to AST traversal - just ensure it's detected
        assert len(violations) >= 1
        assert all(v.method == "commit" for v in violations)

    def test_commit_in_try_except(self, project_root: Path) -> None:
        """Test detection of violations inside try-except blocks."""
        code = """
async def save_user(self, user: User) -> None:
    try:
        self._db.add(user)
        await self._db.commit()
    except Exception as e:
        await self._db.rollback()
        raise
"""
        tree = ast.parse(code)
        checker = TransactionPatternChecker(project_root)
        checker.check_file(project_root / "test.py", tree, code)

        violations = checker.get_violations()
        assert len(violations) == 2
        assert any(v.method == "commit" for v in violations)
        assert any(v.method == "rollback" for v in violations)

    def test_multiple_files_checked(self, project_root: Path) -> None:
        """Test that violations from multiple files are accumulated."""
        code1 = """
async def save_user(self, user: User) -> None:
    await self._db.commit()
"""
        code2 = """
async def delete_user(self, user_id: str) -> None:
    await self._db.commit()
"""
        checker = TransactionPatternChecker(project_root)
        checker.check_file(project_root / "file1.py", ast.parse(code1), code1)
        checker.check_file(project_root / "file2.py", ast.parse(code2), code2)

        violations = checker.get_violations()
        assert len(violations) == 2

    def test_empty_file(self, project_root: Path) -> None:
        """Test that empty files don't cause errors."""
        code = ""
        tree = ast.parse(code)
        checker = TransactionPatternChecker(project_root)
        checker.check_file(project_root / "test.py", tree, code)

        violations = checker.get_violations()
        assert len(violations) == 0

    def test_file_with_no_methods(self, project_root: Path) -> None:
        """Test that files with no methods don't cause errors."""
        code = """
USER_TABLE = "users"
DEFAULT_PAGE_SIZE = 10
"""
        tree = ast.parse(code)
        checker = TransactionPatternChecker(project_root)
        checker.check_file(project_root / "test.py", tree, code)

        violations = checker.get_violations()
        assert len(violations) == 0


class TestUnitOfWorkUsageChecker:
    """Tests for Unit of Work usage checker in UseCases."""

    def test_usecase_with_proper_uow_usage(self, project_root: Path) -> None:
        """Test that proper UoW usage has no violations."""
        code = """
from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface

class UpdateChatSessionTitleUseCase:
    def __init__(self, uow: UnitOfWorkInterface):
        self._uow = uow

    async def execute(self, request):
        async with self._uow:
            session = await self._uow.chat_session_query.get_session_by_id(request.session_id)
            updated_session = await self._uow.chat_session_command.update_session(session)
            await self._uow.commit()
            return updated_session
"""
        tree = ast.parse(code)
        checker = TransactionPatternChecker(project_root)
        usecase_file = project_root / "filomesa" / "usecase" / "test.py"
        usecase_file.parent.mkdir(parents=True, exist_ok=True)
        checker.check_usecase_uow_usage(usecase_file, tree, code)

        violations = checker.get_uow_usage_violations()
        assert len(violations) == 0

    def test_usecase_without_async_with(self, project_root: Path) -> None:
        """Test detection of UseCase that doesn't use async with."""
        code = """
from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface

class UpdateChatSessionTitleUseCase:
    def __init__(self, uow: UnitOfWorkInterface):
        self._uow = uow

    async def execute(self, request):
        session = await self._uow.chat_session_query.get_session_by_id(request.session_id)
        await self._uow.commit()
        return session
"""
        tree = ast.parse(code)
        checker = TransactionPatternChecker(project_root)
        usecase_file = project_root / "filomesa" / "usecase" / "test.py"
        usecase_file.parent.mkdir(parents=True, exist_ok=True)
        checker.check_usecase_uow_usage(usecase_file, tree, code)

        violations = checker.get_uow_usage_violations()
        assert len(violations) == 1
        assert violations[0].class_name == "UpdateChatSessionTitleUseCase"
        assert not violations[0].has_async_with
        assert "does not use 'async with self._uow:'" in violations[0].reason

    def test_usecase_without_commit(self, project_root: Path) -> None:
        """Test detection of UseCase that doesn't call commit()."""
        code = """
from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface

class UpdateChatSessionTitleUseCase:
    def __init__(self, uow: UnitOfWorkInterface):
        self._uow = uow

    async def execute(self, request):
        async with self._uow:
            session = await self._uow.chat_session_query.get_session_by_id(request.session_id)
            updated_session = await self._uow.chat_session_command.update_session(session)
            return updated_session
"""
        tree = ast.parse(code)
        checker = TransactionPatternChecker(project_root)
        usecase_file = project_root / "filomesa" / "usecase" / "test.py"
        usecase_file.parent.mkdir(parents=True, exist_ok=True)
        checker.check_usecase_uow_usage(usecase_file, tree, code)

        violations = checker.get_uow_usage_violations()
        assert len(violations) == 1
        assert violations[0].class_name == "UpdateChatSessionTitleUseCase"
        assert violations[0].has_async_with
        assert not violations[0].has_commit
        assert "does not call 'await self._uow.commit()'" in violations[0].reason

    def test_non_usecase_file_skipped(self, project_root: Path) -> None:
        """Test that non-usecase files are skipped."""
        code = """
from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface

class SomeOtherClass:
    def __init__(self, uow: UnitOfWorkInterface):
        self._uow = uow
"""
        tree = ast.parse(code)
        checker = TransactionPatternChecker(project_root)
        infrastructure_file = project_root / "filomesa" / "infrastructure" / "test.py"
        infrastructure_file.parent.mkdir(parents=True, exist_ok=True)
        checker.check_usecase_uow_usage(infrastructure_file, tree, code)

        violations = checker.get_uow_usage_violations()
        assert len(violations) == 0

    def test_usecase_without_uow_interface(self, project_root: Path) -> None:
        """Test that UseCases not using UnitOfWorkInterface are skipped."""
        code = """
class SimpleUseCase:
    async def execute(self, request):
        return "result"
"""
        tree = ast.parse(code)
        checker = TransactionPatternChecker(project_root)
        usecase_file = project_root / "filomesa" / "usecase" / "test.py"
        usecase_file.parent.mkdir(parents=True, exist_ok=True)
        checker.check_usecase_uow_usage(usecase_file, tree, code)

        violations = checker.get_uow_usage_violations()
        assert len(violations) == 0
