"""Tests for check_chat_usecase_owner_scope script."""

from pathlib import Path

from scripts.lint.py.architecture.check_chat_usecase_owner_scope import run_check


def _write_chat_usecase(tmp_path: Path, content: str) -> None:
    target_dir = tmp_path / "filomesa" / "usecase" / "chat"
    target_dir.mkdir(parents=True, exist_ok=True)
    (target_dir / "sample.py").write_text(content, encoding="utf-8")


def test_flags_raw_session_lookup_without_owner_guard(tmp_path: Path) -> None:
    _write_chat_usecase(
        tmp_path,
        """
class Sample:
    async def execute(self, request):
        return await self._uow.chat_session_query.get_session_by_id(request.session_id)
""",
    )

    violations = run_check(tmp_path)
    assert len(violations) == 1
    assert "get_session_by_id" in violations[0].message


def test_allows_session_lookup_with_owner_guard(tmp_path: Path) -> None:
    _write_chat_usecase(
        tmp_path,
        """
class Sample:
    async def execute(self, request):
        session = await self._uow.chat_session_query.get_session_by_id_for_user(
            request.user_id,
            request.session_id,
        )
        if session is None:
            return await self._uow.chat_session_query.get_session_by_id(request.session_id)
        return session
""",
    )

    assert run_check(tmp_path) == []


def test_flags_raw_message_lookup_without_session_scope(tmp_path: Path) -> None:
    _write_chat_usecase(
        tmp_path,
        """
class Sample:
    async def execute(self, request):
        return await self._uow.chat_message_by_id_query.get_message_by_id(request.message_id)
""",
    )

    violations = run_check(tmp_path)
    assert len(violations) == 1
    assert "get_message_by_id" in violations[0].message


def test_allows_message_lookup_with_session_scope(tmp_path: Path) -> None:
    _write_chat_usecase(
        tmp_path,
        """
class Sample:
    async def execute(self, request):
        message = await self._uow.chat_message_by_id_query.get_message_in_session(
            request.session_id,
            request.message_id,
        )
        if message is None:
            message = await self._uow.chat_message_by_id_query.get_message_by_id(request.message_id)
        return message
""",
    )

    assert run_check(tmp_path) == []


def test_ignore_comment_suppresses_violation(tmp_path: Path) -> None:
    _write_chat_usecase(
        tmp_path,
        """
class Sample:
    # lint-ignore: chat-usecase-owner-scope - reviewed uniqueness lookup
    async def execute(self, request):
        return await self._uow.chat_message_by_id_query.get_message_by_id(request.message_id)
""",
    )

    assert run_check(tmp_path) == []


def test_flags_legacy_message_query_lookup_without_session_scope(tmp_path: Path) -> None:
    _write_chat_usecase(
        tmp_path,
        """
class Sample:
    async def execute(self, request):
        return await self._uow.chat_message_query.get_message_by_id(request.message_id)
""",
    )

    violations = run_check(tmp_path)
    assert len(violations) == 1
    assert "get_message_by_id" in violations[0].message
