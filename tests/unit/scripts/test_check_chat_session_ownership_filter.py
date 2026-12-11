"""Tests for check_chat_session_ownership_filter script."""

from pathlib import Path

from scripts.lint.py.architecture.check_chat_session_ownership_filter import run_check


def _write_repo_file(tmp_path: Path, content: str) -> None:
    repo_dir = tmp_path / "filomesa" / "infrastructure" / "database" / "repositories"
    repo_dir.mkdir(parents=True, exist_ok=True)
    (repo_dir / "sample_repository.py").write_text(content, encoding="utf-8")


def test_flags_join_without_chat_session_user_id_filter(tmp_path: Path) -> None:
    _write_repo_file(
        tmp_path,
        """
from filomesa.infrastructure.database.chat_models import ChatMessage, ChatSession


class SampleRepositoryImpl:
    async def find_media_references(self, user_id, media_asset_id):
        statement = (
            select(ChatSession.id)
            .select_from(ChatMessageMediaAssetModel)
            .join(ChatMessage, ChatMessage.id == ChatMessageMediaAssetModel.chat_message_id)
            .join(ChatSession, ChatSession.id == ChatMessage.session_id)
            .where(
                ChatMessageMediaAssetModel.media_asset_id == media_asset_id,
                ChatMessage.user_id == user_id,
            )
        )
        return statement
""",
    )

    violations = run_check(tmp_path)
    assert len(violations) == 1
    assert violations[0].function_name == "find_media_references"


def test_does_not_flag_when_chat_session_user_id_filter_present(tmp_path: Path) -> None:
    _write_repo_file(
        tmp_path,
        """
from filomesa.infrastructure.database.chat_models import ChatMessage, ChatSession


class SampleRepositoryImpl:
    async def find_media_references(self, user_id, media_asset_id):
        statement = (
            select(ChatSession.id)
            .join(ChatMessage, ChatMessage.id == ChatMessageMediaAssetModel.chat_message_id)
            .join(ChatSession, ChatSession.id == ChatMessage.session_id)
            .where(
                ChatMessageMediaAssetModel.media_asset_id == media_asset_id,
                ChatMessage.user_id == user_id,
                ChatSession.user_id == user_id,
            )
        )
        return statement
""",
    )

    assert run_check(tmp_path) == []


def test_does_not_flag_cast_wrapped_chat_session_user_id_filter(tmp_path: Path) -> None:
    _write_repo_file(
        tmp_path,
        """
from typing import Any, cast
from filomesa.infrastructure.database.chat_models import ChatMessage, ChatSession


class SampleRepositoryImpl:
    async def find_media_references(self, user_id, media_asset_id):
        statement = (
            select(ChatSession.id)
            .join(ChatSession, cast(Any, ChatSession.id) == cast(Any, ChatMessage.session_id))
            .where(
                cast(Any, ChatSession.user_id) == user_id,
            )
        )
        return statement
""",
    )

    assert run_check(tmp_path) == []


def test_does_not_flag_functions_without_user_id_argument(tmp_path: Path) -> None:
    _write_repo_file(
        tmp_path,
        """
from filomesa.infrastructure.database.chat_models import ChatMessage, ChatSession


class SampleRepositoryImpl:
    def _build_search_stmt(self, session_id, query):
        stmt = select(ChatMessage).join(ChatSession, ChatSession.id == ChatMessage.session_id)
        stmt = stmt.where(ChatMessage.session_id == session_id)
        return stmt
""",
    )

    assert run_check(tmp_path) == []


def test_does_not_flag_functions_without_chat_session_join(tmp_path: Path) -> None:
    _write_repo_file(
        tmp_path,
        """
from filomesa.infrastructure.database.chat_models import ChatMessage, ChatSession


class SampleRepositoryImpl:
    async def list_step_records(self, user_id, execution_ids):
        stmt = select(WorkflowExecutionStep).where(
            WorkflowExecutionStep.execution_id.in_(execution_ids),
        )
        return stmt
""",
    )

    assert run_check(tmp_path) == []


def test_ignore_comment_suppresses_violation(tmp_path: Path) -> None:
    _write_repo_file(
        tmp_path,
        """
from filomesa.infrastructure.database.chat_models import ChatMessage, ChatSession


class SampleRepositoryImpl:
    # lint-ignore: chat-session-ownership-filter - reviewed manually
    async def find_media_references(self, user_id, media_asset_id):
        statement = (
            select(ChatSession.id)
            .join(ChatSession, ChatSession.id == ChatMessage.session_id)
            .where(ChatMessage.user_id == user_id)
        )
        return statement
""",
    )

    assert run_check(tmp_path) == []


def test_resolves_chat_session_import_alias(tmp_path: Path) -> None:
    _write_repo_file(
        tmp_path,
        """
from filomesa.infrastructure.database.models import ChatSession as InfraChatSession


class SampleRepositoryImpl:
    async def list_execution_logs(self, user_id, query):
        stmt = (
            select(WorkflowExecution)
            .join(InfraChatSession, WorkflowExecution.session_id == InfraChatSession.id)
            .where(InfraChatSession.user_id == user_id)
        )
        return stmt
""",
    )

    assert run_check(tmp_path) == []


def test_flags_missing_filter_with_import_alias(tmp_path: Path) -> None:
    _write_repo_file(
        tmp_path,
        """
from filomesa.infrastructure.database.models import ChatSession as InfraChatSession


class SampleRepositoryImpl:
    async def list_execution_logs(self, user_id, query):
        stmt = (
            select(WorkflowExecution)
            .join(InfraChatSession, WorkflowExecution.session_id == InfraChatSession.id)
            .where(WorkflowExecution.workflow_id == query)
        )
        return stmt
""",
    )

    violations = run_check(tmp_path)
    assert len(violations) == 1
    assert violations[0].function_name == "list_execution_logs"
