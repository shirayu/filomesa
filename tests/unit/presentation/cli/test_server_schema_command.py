"""Tests for SchemaCommand."""

import argparse
import io
import sys
from pathlib import Path
from unittest.mock import MagicMock

from pydantic import BaseModel
from pytest import MonkeyPatch

from filomesa.presentation.cli.schema_command import SchemaCommand


def test_schema_command_lists_schemas(monkeypatch: MonkeyPatch) -> None:
    schema_command = SchemaCommand()

    class DummySchema(BaseModel):
        """Dummy schema for listing test."""

        foo: str = "bar"

    args = argparse.Namespace(format="json", output=None, export_schema=None, list_schemas=True)

    monkeypatch.setattr(schema_command, "_get_schema_mapping", lambda: {"Dummy": DummySchema})
    mock_console = MagicMock()
    monkeypatch.setattr("filomesa.presentation.cli.schema_command.rich_console", mock_console)

    result = schema_command.handle(args)

    assert result is True
    mock_console.print_header.assert_called_once_with("Available Export Schemas", "")
    mock_console.print_info.assert_called_once()


def test_schema_command_exports_schema_to_yaml(tmp_path: Path, monkeypatch: MonkeyPatch) -> None:
    schema_command = SchemaCommand()

    class ExportableSchema(BaseModel):
        """Schema used for YAML export testing."""

        foo: str

    args = argparse.Namespace(
        format="yaml",
        output=str(tmp_path / "schema.yaml"),
        export_schema="ExportableSchema",
        list_schemas=False,
    )

    monkeypatch.setattr(  # pyright: ignore[reportUnknownArgumentType]  # setup app factory is replaced by a mock
        schema_command,
        "_get_schema_mapping",
        lambda: {"ExportableSchema": ExportableSchema},
    )

    mock_console = MagicMock()
    monkeypatch.setattr("filomesa.presentation.cli.schema_command.rich_console", mock_console)

    result = schema_command.handle(args)

    assert result is True
    content = Path(args.output).read_text(encoding="utf-8")
    assert "title: ExportableSchema" in content
    mock_console.print_success.assert_called_once()


def test_schema_command_writes_yaml_to_stdout(monkeypatch: MonkeyPatch) -> None:
    schema_command = SchemaCommand()

    class ExportableSchema(BaseModel):
        """Schema used for stdout YAML export testing."""

        foo: str = "value"

    args = argparse.Namespace(
        format="yaml",
        output=None,
        export_schema="ExportableSchema",
        list_schemas=False,
    )

    monkeypatch.setattr(
        schema_command,
        "_get_schema_mapping",
        lambda: {"ExportableSchema": ExportableSchema},
    )

    mock_console = MagicMock()
    monkeypatch.setattr("filomesa.presentation.cli.schema_command.rich_console", mock_console)

    buffer = io.StringIO()
    monkeypatch.setattr(sys, "stdout", buffer)

    result = schema_command.handle(args)

    assert result is True
    assert "title: ExportableSchema" in buffer.getvalue()
    mock_console.print_success.assert_not_called()


def test_schema_command_generates_openapi_schema_json(monkeypatch: MonkeyPatch) -> None:
    schema_command = SchemaCommand()

    args = argparse.Namespace(
        format="json",
        output=None,
        export_schema=None,
        list_schemas=False,
    )

    mock_app = MagicMock()
    mock_app.openapi.return_value = {"openapi": "3.0.0", "info": {"title": "Test API"}}
    monkeypatch.setattr("filomesa.presentation.app_factory.create_schema_app", lambda: mock_app)

    mock_console = MagicMock()
    monkeypatch.setattr("filomesa.presentation.cli.schema_command.rich_console", mock_console)

    buffer = io.StringIO()
    monkeypatch.setattr(sys, "stdout", buffer)

    result = schema_command.handle(args)

    assert result is True
    assert "openapi" in buffer.getvalue()
    assert "Test API" in buffer.getvalue()


def test_schema_command_generates_setup_server_openapi_schema(monkeypatch: MonkeyPatch) -> None:
    schema_command = SchemaCommand()
    args = argparse.Namespace(format="json", output=None, export_schema=None, setup=True, list_schemas=False)
    mock_app = MagicMock()
    mock_app.openapi.return_value = {"openapi": "3.0.0", "info": {"title": "Setup API"}}
    monkeypatch.setattr(  # pyright: ignore[reportUnknownArgumentType]  # setup app factory is replaced by a mock
        "filomesa.presentation.setup_server.app_factory.create_setup_app",
        lambda **_: mock_app,  # pyright: ignore[reportUnknownLambdaType, reportUnknownArgumentType]  # setup app factory is replaced by a mock
    )
    monkeypatch.setattr("filomesa.presentation.cli.schema_command.rich_console", MagicMock())
    buffer = io.StringIO()
    monkeypatch.setattr(sys, "stdout", buffer)

    assert schema_command.handle(args) is True
    assert "Setup API" in buffer.getvalue()


def test_schema_command_handles_invalid_schema_name(monkeypatch: MonkeyPatch) -> None:
    schema_command = SchemaCommand()

    class DummySchema(BaseModel):
        """Dummy schema."""

        foo: str = "bar"

    args = argparse.Namespace(
        format="json",
        output=None,
        export_schema="NonExistent",
        list_schemas=False,
    )

    monkeypatch.setattr(schema_command, "_get_schema_mapping", lambda: {"Dummy": DummySchema})
    mock_console = MagicMock()
    monkeypatch.setattr("filomesa.presentation.cli.schema_command.rich_console", mock_console)

    # The handle method catches AppException and returns False
    result = schema_command.handle(args)

    assert result is False
    # Verify that an error was printed
    assert mock_console.print_error.call_count >= 1


def test_schema_command_handles_generic_exception(monkeypatch: MonkeyPatch) -> None:
    schema_command = SchemaCommand()

    args = argparse.Namespace(
        format="json",
        output=None,
        export_schema=None,
        list_schemas=False,
    )

    monkeypatch.setattr(
        "filomesa.presentation.app_factory.create_schema_app",
        MagicMock(side_effect=RuntimeError("Unexpected error")),
    )

    mock_console = MagicMock()
    monkeypatch.setattr("filomesa.presentation.cli.schema_command.rich_console", mock_console)

    result = schema_command.handle(args)

    assert result is False
    mock_console.print_error.assert_called_once()
    error_message = mock_console.print_error.call_args.args[0]
    assert "Unexpected error" in error_message


def test_schema_command_add_arguments() -> None:
    schema_command = SchemaCommand()
    parser = argparse.ArgumentParser()
    schema_command.add_arguments(parser)

    # Verify expected arguments are added
    args = parser.parse_args(["--format", "yaml", "--output", "out.yaml", "--export-schema", "TestSchema"])
    assert args.format == "yaml"
    assert args.output == "out.yaml"
    assert args.export_schema == "TestSchema"
