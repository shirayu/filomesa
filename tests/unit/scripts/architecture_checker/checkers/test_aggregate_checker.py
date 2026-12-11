"""Tests for aggregate checker."""

import ast
from pathlib import Path

import pytest

from scripts.packages.architecture_checker.checkers.aggregate_checker import AggregateChecker
from scripts.packages.architecture_checker.models.config import AggregateConfig


@pytest.fixture
def project_root(tmp_path: Path) -> Path:
    """Create a temporary project root directory."""
    return tmp_path


@pytest.fixture
def aggregate_config() -> AggregateConfig:
    """Create aggregate configuration for testing."""
    return AggregateConfig(
        aggregates={
            "ChatSession": ["ChatMessage"],
            "User": ["ApiKey"],
        }
    )


class TestAggregateChecker:
    """Tests for AggregateChecker."""

    def test_no_violations_for_aggregate_root_save(self, project_root: Path, aggregate_config: AggregateConfig) -> None:
        """Test that saving aggregate root entities is allowed."""
        code = """
async def save_chat_session(self, session: ChatSession) -> None:
    self.db.add(session)
    await self.db.flush()
"""
        tree = ast.parse(code)
        checker = AggregateChecker(project_root, aggregate_config)
        checker.check_file(project_root / "test.py", tree)

        assert len(checker.get_violations()) == 0

    def test_violation_for_child_entity_save(self, project_root: Path, aggregate_config: AggregateConfig) -> None:
        """Test that directly saving child entities is flagged as violation."""
        code = """
async def save_chat_message(self, message: ChatMessage) -> None:
    self.db.add(message)
    await self.db.flush()
"""
        tree = ast.parse(code)
        checker = AggregateChecker(project_root, aggregate_config)
        checker.check_file(project_root / "test.py", tree)

        violations = checker.get_violations()
        assert len(violations) == 1
        assert violations[0].entity_name == "ChatMessage"
        assert violations[0].aggregate_root == "ChatSession"
        assert violations[0].violation_type == "direct_save"
        assert violations[0].method_name == "save_chat_message"

    def test_violation_for_child_entity_delete(self, project_root: Path, aggregate_config: AggregateConfig) -> None:
        """Test that directly deleting child entities is flagged as violation."""
        code = """
async def delete_api_key(self, key_id: str) -> None:
    await self.db.delete(key_id)
"""
        tree = ast.parse(code)
        checker = AggregateChecker(project_root, aggregate_config)
        checker.check_file(project_root / "test.py", tree)

        violations = checker.get_violations()
        assert len(violations) == 1
        assert violations[0].entity_name == "ApiKey"
        assert violations[0].aggregate_root == "User"
        assert violations[0].violation_type == "direct_delete"

    def test_camel_case_method_name_detection(self, project_root: Path, aggregate_config: AggregateConfig) -> None:
        """Test detection of violations in camelCase method names."""
        code = """
async def saveChatMessage(self, message: ChatMessage) -> None:
    self.db.add(message)
"""
        tree = ast.parse(code)
        checker = AggregateChecker(project_root, aggregate_config)
        checker.check_file(project_root / "test.py", tree)

        violations = checker.get_violations()
        assert len(violations) == 1
        assert violations[0].entity_name == "ChatMessage"

    def test_create_method_detection(self, project_root: Path, aggregate_config: AggregateConfig) -> None:
        """Test detection of violations in create methods."""
        code = """
async def create_chat_message(self, message: ChatMessage) -> ChatMessage:
    self.db.add(message)
    return message
"""
        tree = ast.parse(code)
        checker = AggregateChecker(project_root, aggregate_config)
        checker.check_file(project_root / "test.py", tree)

        violations = checker.get_violations()
        assert len(violations) == 1
        assert violations[0].violation_type == "direct_save"

    def test_remove_method_detection(self, project_root: Path, aggregate_config: AggregateConfig) -> None:
        """Test detection of violations in remove methods."""
        code = """
async def remove_api_key(self, key_id: str) -> None:
    await self.db.remove(key_id)
"""
        tree = ast.parse(code)
        checker = AggregateChecker(project_root, aggregate_config)
        checker.check_file(project_root / "test.py", tree)

        violations = checker.get_violations()
        assert len(violations) == 1
        assert violations[0].violation_type == "direct_delete"

    def test_private_methods_ignored(self, project_root: Path, aggregate_config: AggregateConfig) -> None:
        """Test that private methods are not checked."""
        code = """
async def _save_chat_message(self, message: ChatMessage) -> None:
    self.db.add(message)
"""
        tree = ast.parse(code)
        checker = AggregateChecker(project_root, aggregate_config)
        checker.check_file(project_root / "test.py", tree)

        assert len(checker.get_violations()) == 0

    def test_magic_methods_ignored(self, project_root: Path, aggregate_config: AggregateConfig) -> None:
        """Test that magic methods are not checked."""
        code = """
async def __save_chat_message(self, message: ChatMessage) -> None:
    self.db.add(message)
"""
        tree = ast.parse(code)
        checker = AggregateChecker(project_root, aggregate_config)
        checker.check_file(project_root / "test.py", tree)

        assert len(checker.get_violations()) == 0

    def test_non_child_entity_allowed(self, project_root: Path, aggregate_config: AggregateConfig) -> None:
        """Test that operations on non-child entities are allowed."""
        code = """
async def save_user(self, user: User) -> None:
    self.db.add(user)
"""
        tree = ast.parse(code)
        checker = AggregateChecker(project_root, aggregate_config)
        checker.check_file(project_root / "test.py", tree)

        # User is an aggregate root, not a child entity
        assert len(checker.get_violations()) == 0

    def test_multiple_violations_in_single_file(self, project_root: Path, aggregate_config: AggregateConfig) -> None:
        """Test detection of multiple violations in a single file."""
        code = """
async def save_chat_message(self, message: ChatMessage) -> None:
    self.db.add(message)

async def delete_api_key(self, key_id: str) -> None:
    await self.db.delete(key_id)
"""
        tree = ast.parse(code)
        checker = AggregateChecker(project_root, aggregate_config)
        checker.check_file(project_root / "test.py", tree)

        violations = checker.get_violations()
        assert len(violations) == 2

    def test_get_checked_file_count(self, project_root: Path, aggregate_config: AggregateConfig) -> None:
        """Test that checked file count is tracked correctly."""
        checker = AggregateChecker(project_root, aggregate_config)
        assert checker.get_checked_file_count() == 0

        checker.check_file(project_root / "test1.py", ast.parse(""))
        assert checker.get_checked_file_count() == 1

        checker.check_file(project_root / "test2.py", ast.parse(""))
        assert checker.get_checked_file_count() == 2

    def test_get_violations_by_aggregate(self, project_root: Path, aggregate_config: AggregateConfig) -> None:
        """Test violations can be grouped by aggregate root."""
        code = """
async def save_chat_message(self, message: ChatMessage) -> None:
    self.db.add(message)

async def delete_chat_message(self, message_id: str) -> None:
    await self.db.delete(message_id)

async def delete_api_key(self, key_id: str) -> None:
    await self.db.delete(key_id)
"""
        tree = ast.parse(code)
        checker = AggregateChecker(project_root, aggregate_config)
        checker.check_file(project_root / "test.py", tree)

        violations_by_aggregate = checker.get_violations_by_aggregate()
        assert len(violations_by_aggregate) == 2
        assert "ChatSession" in violations_by_aggregate
        assert "User" in violations_by_aggregate
        assert len(violations_by_aggregate["ChatSession"]) == 2
        assert len(violations_by_aggregate["User"]) == 1

    def test_sync_function_detection(self, project_root: Path, aggregate_config: AggregateConfig) -> None:
        """Test that synchronous functions are also checked."""
        code = """
def save_chat_message(self, message: ChatMessage) -> None:
    self.db.add(message)
"""
        tree = ast.parse(code)
        checker = AggregateChecker(project_root, aggregate_config)
        checker.check_file(project_root / "test.py", tree)

        violations = checker.get_violations()
        assert len(violations) == 1

    def test_entity_name_extraction_snake_case(self, project_root: Path, aggregate_config: AggregateConfig) -> None:
        """Test entity name extraction from snake_case method names."""
        code = """
async def save_chat_message(self, message: ChatMessage) -> None:
    pass
"""
        tree = ast.parse(code)
        checker = AggregateChecker(project_root, aggregate_config)
        checker.check_file(project_root / "test.py", tree)

        violations = checker.get_violations()
        assert len(violations) == 1
        assert violations[0].entity_name == "ChatMessage"

    def test_violation_reason_message(self, project_root: Path, aggregate_config: AggregateConfig) -> None:
        """Test that violation reasons are properly formatted."""
        code = """
async def save_chat_message(self, message: ChatMessage) -> None:
    self.db.add(message)
"""
        tree = ast.parse(code)
        checker = AggregateChecker(project_root, aggregate_config)
        checker.check_file(project_root / "test.py", tree)

        violations = checker.get_violations()
        assert len(violations) == 1
        violation = violations[0]
        assert "ChatMessage" in violation.reason
        assert "ChatSession" in violation.reason
        assert "save_chat_message" in violation.reason
