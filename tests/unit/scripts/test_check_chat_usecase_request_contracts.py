from __future__ import annotations

from pathlib import Path

from scripts.lint.py.architecture.check_chat_usecase_request_contracts import run_check


def _write_contract_files(root: Path, send_field: str, continue_field: str) -> None:
    send_path = root / "filomesa/usecase/chat/send_chat_message.py"
    continue_path = root / "filomesa/usecase/chat/continue_assistant_message_contract.py"
    usecase_path = root / "filomesa/usecase/chat/continue_assistant_message.py"
    send_path.parent.mkdir(parents=True, exist_ok=True)
    continue_path.parent.mkdir(parents=True, exist_ok=True)
    send_path.write_text(
        f"""
class SendChatMessageUseCaseRequest:
    session_id: SessionId
    {send_field}
""".strip(),
        encoding="utf-8",
    )
    continue_path.write_text(
        f"""
class ContinueAssistantMessageUseCaseRequest:
    session_id: SessionId
    {continue_field}
""".strip(),
        encoding="utf-8",
    )
    usecase_path.write_text(
        """
def persist_continuation(assistant_prefix, stream_state):
    merged_content = merge_continuation_prefix_parts(assistant_prefix, stream_state.content)
    return merged_content.content
""".strip(),
        encoding="utf-8",
    )


def test_run_check_accepts_required_assistant_message_id(tmp_path: Path) -> None:
    _write_contract_files(
        tmp_path,
        "assistant_message_id: MessageId",
        "assistant_message_id: MessageId",
    )

    assert run_check(tmp_path) == []


def test_run_check_rejects_default_factory(tmp_path: Path) -> None:
    _write_contract_files(
        tmp_path,
        "assistant_message_id: MessageId = Field(default_factory=generate_message_id)",
        "assistant_message_id: MessageId",
    )

    issues = run_check(tmp_path)

    assert len(issues) == 1
    assert "SendChatMessageUseCaseRequest.assistant_message_id must be required" in issues[0].message


def test_run_check_rejects_default_value(tmp_path: Path) -> None:
    _write_contract_files(
        tmp_path,
        "assistant_message_id: MessageId",
        "assistant_message_id: MessageId | None = None",
    )

    issues = run_check(tmp_path)

    assert len(issues) == 1
    assert "ContinueAssistantMessageUseCaseRequest.assistant_message_id must be required" in issues[0].message


def test_run_check_rejects_missing_field(tmp_path: Path) -> None:
    _write_contract_files(
        tmp_path,
        "message: ChatMessage",
        "assistant_message_id: MessageId",
    )

    issues = run_check(tmp_path)

    assert len(issues) == 1
    assert "SendChatMessageUseCaseRequest.assistant_message_id is missing" in issues[0].message


def test_run_check_rejects_direct_continuation_prefix_concat(tmp_path: Path) -> None:
    _write_contract_files(
        tmp_path,
        "assistant_message_id: MessageId",
        "assistant_message_id: MessageId",
    )
    usecase_path = tmp_path / "filomesa/usecase/chat/continue_assistant_message.py"
    usecase_path.write_text(
        """
def persist_continuation(assistant_prefix, stream_state):
    full_content = assistant_prefix + stream_state.content
    return full_content
""".strip(),
        encoding="utf-8",
    )

    issues = run_check(tmp_path)

    assert len(issues) == 1
    assert "merge_continuation_prefix_parts" in issues[0].message


def test_run_check_rejects_direct_continuation_prefix_f_string(tmp_path: Path) -> None:
    _write_contract_files(
        tmp_path,
        "assistant_message_id: MessageId",
        "assistant_message_id: MessageId",
    )
    usecase_path = tmp_path / "filomesa/usecase/chat/continue_assistant_message.py"
    usecase_path.write_text(
        """
def persist_continuation(assistant_prefix, stream_state):
    return f"{assistant_prefix}{stream_state.content}"
""".strip(),
        encoding="utf-8",
    )

    issues = run_check(tmp_path)

    assert len(issues) == 1
    assert "assistant continuation" in issues[0].message
