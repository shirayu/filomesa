"""Tests for the strict JSONL browser-check driver contract."""

# pyright: reportMissingImports=false
# pyright: reportUnknownVariableType=false
# pyright: reportUnknownMemberType=false
# pyright: reportUnknownArgumentType=false

from pathlib import Path
from unittest.mock import Mock

import pytest
from contract import (
    ContractError,
    FillCommand,
    FocusCommand,
    HoverCommand,
    PressCommand,
    ReloadCommand,
    ScreenshotCommand,
    parse_jsonl,
)
from driver import BrowserErrorCounter, _exit_code_for, login


def test_jsonl_preserves_fill_text_and_validates_screenshots(tmp_path: Path) -> None:
    commands = parse_jsonl(
        '{"op":"fill","selector":"#input","value":" \\u65e5\\u672c\\u8a9e with spaces and \\"quotes\\" "}\n'
        '{"op":"screenshot","name":"screenshots/chat.png"}',
        run_directory=tmp_path,
    )

    assert isinstance(commands[0], FillCommand)
    assert commands[0].value == ' \u65e5\u672c\u8a9e with spaces and "quotes" '
    assert isinstance(commands[1], ScreenshotCommand)


@pytest.mark.parametrize(
    "text, expected",
    [
        ('{"op":"click","selector":"#x","extra":true}', "extra"),
        ('{"op":"unknown","selector":"#x"}', "invalid command"),
        ("not-json", "invalid JSON"),
    ],
)
def test_jsonl_rejects_invalid_commands_before_execution(tmp_path: Path, text: str, expected: str) -> None:
    with pytest.raises(ContractError, match=expected):
        parse_jsonl(text, run_directory=tmp_path)


def test_screenshot_cannot_escape_run_directory(tmp_path: Path) -> None:
    with pytest.raises(ContractError, match="relative"):
        parse_jsonl('{"op":"screenshot","name":"../outside.png"}', run_directory=tmp_path)


def test_jsonl_accepts_press_command(tmp_path: Path) -> None:
    commands = parse_jsonl(
        '{"op":"press","selector":"[data-testid=chat-input]","key":"Enter"}',
        run_directory=tmp_path,
    )

    assert isinstance(commands[0], PressCommand)
    assert commands[0].selector == "[data-testid=chat-input]"
    assert commands[0].key == "Enter"


def test_jsonl_accepts_focus_command(tmp_path: Path) -> None:
    commands = parse_jsonl(
        '{"op":"focus","selector":"[data-testid=chat-input]"}',
        run_directory=tmp_path,
    )

    assert isinstance(commands[0], FocusCommand)
    assert commands[0].selector == "[data-testid=chat-input]"


def test_jsonl_accepts_hover_command(tmp_path: Path) -> None:
    commands = parse_jsonl(
        '{"op":"hover","selector":"[data-testid=menu-trigger]"}',
        run_directory=tmp_path,
    )

    assert isinstance(commands[0], HoverCommand)
    assert commands[0].selector == "[data-testid=menu-trigger]"


def test_jsonl_accepts_reload_command(tmp_path: Path) -> None:
    commands = parse_jsonl('{"op":"reload"}', run_directory=tmp_path)

    assert isinstance(commands[0], ReloadCommand)


def test_browser_error_counter_ignores_non_error_console_messages() -> None:
    errors = BrowserErrorCounter()

    errors.on_console("log", "informational message")
    errors.on_console("warning", "a warning")

    assert errors.count == 0


def test_browser_error_counter_counts_console_errors_and_page_errors() -> None:
    errors = BrowserErrorCounter()

    errors.on_console("error", "TypeError: boom")
    errors.on_page_error(RuntimeError("uncaught"))

    assert errors.count == 2


def test_exit_code_is_zero_when_no_browser_errors_were_reported() -> None:
    assert _exit_code_for(BrowserErrorCounter()) == 0


def test_exit_code_is_nonzero_when_a_browser_error_was_reported() -> None:
    errors = BrowserErrorCounter()
    errors.on_console("error", "TypeError: boom")

    assert _exit_code_for(errors) == 1


def test_login_uses_cookie_named_by_csrf_response(tmp_path: Path) -> None:
    page = Mock()
    page.request.get.return_value.json.return_value = {"cookie_name": "__Secure-filomesa_csrf_token"}
    page.context.cookies.return_value = [
        {"name": "filomesa_csrf_token", "value": "old"},
        {"name": "__Secure-filomesa_csrf_token", "value": "current"},
    ]
    credentials = tmp_path / "credentials.json"
    credentials.write_text('{"username":"tester","password":"example"}', encoding="utf-8")

    login(page, "https://example.test", credentials)

    assert page.request.post.call_args.kwargs["headers"]["X-CSRF-Token"] == "current"
