"""Strict runtime contracts for the local application check."""

from __future__ import annotations

import json
from enum import StrEnum
from pathlib import Path
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StrictInt, StrictStr, TypeAdapter, ValidationError


class DriverOp(StrEnum):
    """Operations understood by the browser driver."""

    NAV = "nav"
    RELOAD = "reload"
    WAIT_FOR = "wait_for"
    CLICK = "click"
    CLICK_LAST = "click_last"
    FILL = "fill"
    PRESS = "press"
    FOCUS = "focus"
    HOVER = "hover"
    RESIZE = "resize"
    SLEEP = "sleep"
    SCREENSHOT = "screenshot"
    SCROLL_INTO_VIEW = "scroll_into_view"
    SCROLL_BY = "scroll_by"
    EVAL = "eval"


class UpstreamMode(StrEnum):
    """Upstream selection for a local application check."""

    FAKE = "fake"
    REAL = "real"


class FakeScenario(StrEnum):
    """Deterministic fake upstream behavior."""

    NORMAL = "normal"
    DELAY = "delay"
    MIDSTREAM_ERROR = "midstream_error"
    MALFORMED_RESPONSE = "malformed_response"
    MARKDOWN_IMAGES = "markdown_images"
    DECISION = "decision"


class RunUserRole(StrEnum):
    """Role assigned to the temporary check user."""

    USER = "user"
    ADMIN = "admin"


class DatabaseCleanupStatus(StrEnum):
    """Database cleanup result recorded in a run receipt."""

    PENDING = "pending"
    DELETED = "deleted"
    ALREADY_DELETED = "already_deleted"
    FAILED = "failed"


class StorageCleanupStatus(StrEnum):
    """Object-storage cleanup result recorded in a run receipt."""

    PENDING = "pending"
    DELETED = "deleted"
    NOT_ATTEMPTED = "not_attempted"
    FAILED = "failed"


class CleanupStatus(StrEnum):
    """Aggregate cleanup result used for launcher exit and retry decisions."""

    PENDING = "pending"
    DELETED = "deleted"
    DB_FAILED = "db_failed"
    STORAGE_PENDING = "db_deleted/storage_pending"


class _Command(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class NavCommand(_Command):
    op: Literal[DriverOp.NAV]
    path: StrictStr = Field(min_length=1, max_length=2048)


class ReloadCommand(_Command):
    op: Literal[DriverOp.RELOAD]


class SelectorCommand(_Command):
    selector: StrictStr = Field(min_length=1, max_length=2048)


class WaitForCommand(SelectorCommand):
    op: Literal[DriverOp.WAIT_FOR]


class ClickCommand(SelectorCommand):
    op: Literal[DriverOp.CLICK]


class ClickLastCommand(SelectorCommand):
    op: Literal[DriverOp.CLICK_LAST]


class FillCommand(SelectorCommand):
    op: Literal[DriverOp.FILL]
    value: StrictStr = Field(max_length=10_000)


class PressCommand(SelectorCommand):
    op: Literal[DriverOp.PRESS]
    key: StrictStr = Field(min_length=1, max_length=64)


class FocusCommand(SelectorCommand):
    op: Literal[DriverOp.FOCUS]


class HoverCommand(SelectorCommand):
    op: Literal[DriverOp.HOVER]


class ResizeCommand(_Command):
    op: Literal[DriverOp.RESIZE]
    width: StrictInt = Field(ge=320, le=4096)
    height: StrictInt = Field(ge=240, le=4096)


class SleepCommand(_Command):
    op: Literal[DriverOp.SLEEP]
    milliseconds: StrictInt = Field(ge=0, le=120_000)


class ScreenshotCommand(_Command):
    op: Literal[DriverOp.SCREENSHOT]
    name: StrictStr = Field(min_length=1, max_length=255)


class ScrollIntoViewCommand(SelectorCommand):
    op: Literal[DriverOp.SCROLL_INTO_VIEW]


class ScrollByCommand(_Command):
    op: Literal[DriverOp.SCROLL_BY]
    selector: StrictStr | None = Field(default=None, min_length=1, max_length=2048)
    x: StrictInt = Field(default=0, ge=-1_000_000, le=1_000_000)
    y: StrictInt = Field(default=0, ge=-1_000_000, le=1_000_000)


class EvalCommand(_Command):
    """Diagnostic-only: runs `script` as a page.evaluate function body and logs its result.

    Never used for pass/fail assertions; the driver does not compare or act on the
    returned value, so this op cannot be validated ahead of a browser run like other
    commands. Prefer a dedicated op when the check only needs one fixed operation.
    """

    op: Literal[DriverOp.EVAL]
    script: StrictStr = Field(min_length=1, max_length=10_000)


type DriverCommand = Annotated[
    NavCommand
    | ReloadCommand
    | WaitForCommand
    | ClickCommand
    | ClickLastCommand
    | FillCommand
    | PressCommand
    | FocusCommand
    | HoverCommand
    | ResizeCommand
    | SleepCommand
    | ScreenshotCommand
    | ScrollIntoViewCommand
    | ScrollByCommand
    | EvalCommand,
    Field(discriminator="op"),
]

_COMMAND_ADAPTER: TypeAdapter[DriverCommand] = TypeAdapter(DriverCommand)


class ContractError(ValueError):
    """A user-facing contract error with a stable line number."""


def _format_validation_error(line_number: int, error: ValidationError) -> str:
    locations = ", ".join(".".join(str(part) for part in item["loc"]) for item in error.errors())
    return f"line {line_number}: invalid command ({locations}): {error}"


def _validate_screenshot_path(run_directory: Path, name: str, line_number: int) -> Path:
    candidate = Path(name)
    if candidate.is_absolute() or any(part in {"", ".", ".."} for part in candidate.parts):
        raise ContractError(f"line {line_number}: screenshot name must be relative without '..': {name!r}")

    run_directory = run_directory.resolve()
    destination = (run_directory / candidate).resolve(strict=False)
    try:
        destination.relative_to(run_directory)
    except ValueError as error:
        raise ContractError(f"line {line_number}: screenshot path escapes run directory") from error

    current = run_directory
    for part in candidate.parts:
        current = current / part
        if current.is_symlink():
            raise ContractError(f"line {line_number}: screenshot path must not traverse a symlink: {name!r}")
    return destination


def parse_jsonl(text: str, *, run_directory: Path) -> list[DriverCommand]:
    """Parse and validate every JSONL command before browser startup."""
    commands: list[DriverCommand] = []
    for line_number, raw_line in enumerate(text.splitlines(), start=1):
        if not raw_line.strip():
            continue
        try:
            value = json.loads(raw_line)
        except json.JSONDecodeError as error:
            raise ContractError(f"line {line_number}: invalid JSON: {error.msg}") from error
        if not isinstance(value, dict):
            raise ContractError(f"line {line_number}: command must be a JSON object")
        try:
            command = _COMMAND_ADAPTER.validate_python(value)
        except ValidationError as error:
            raise ContractError(_format_validation_error(line_number, error)) from error
        if isinstance(command, ScreenshotCommand):
            _validate_screenshot_path(run_directory, command.name, line_number)
        commands.append(command)
    return commands


def load_jsonl_script(script_path: Path) -> list[DriverCommand]:
    """Load a `.jsonl` script and validate it completely."""
    if script_path.suffix != ".jsonl":
        raise ContractError("driver accepts JSONL scripts with a .jsonl extension only")
    try:
        text = script_path.read_text(encoding="utf-8")
    except OSError as error:
        raise ContractError(f"cannot read script {script_path}: {error}") from error
    return parse_jsonl(text, run_directory=script_path.parent)


__all__ = [
    "ClickCommand",
    "ClickLastCommand",
    "CleanupStatus",
    "ContractError",
    "DatabaseCleanupStatus",
    "DriverCommand",
    "DriverOp",
    "EvalCommand",
    "FakeScenario",
    "FillCommand",
    "FocusCommand",
    "HoverCommand",
    "NavCommand",
    "ReloadCommand",
    "PressCommand",
    "ResizeCommand",
    "RunUserRole",
    "StorageCleanupStatus",
    "ScreenshotCommand",
    "ScrollByCommand",
    "ScrollIntoViewCommand",
    "SleepCommand",
    "UpstreamMode",
    "WaitForCommand",
    "load_jsonl_script",
    "parse_jsonl",
]
