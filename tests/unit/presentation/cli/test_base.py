"""Tests for CLI base classes."""

import argparse

from filomesa.presentation.cli.base import BaseCommandGroup, BaseLeafCommand


class DummyCommand:
    """Dummy command for testing."""

    name = "dummy"
    help = "Dummy command for testing"
    requires_database = False

    def add_arguments(self, parser: argparse.ArgumentParser) -> None:
        """Add dummy arguments."""
        parser.add_argument("--dummy-arg", type=str, help="Dummy argument")

    def handle(self, args: argparse.Namespace) -> bool:
        """Handle dummy command."""
        return True


class TestCommandGroup(BaseCommandGroup):
    """Test command group."""

    name = "test"
    help = "Test command group"
    commands = {"dummy": DummyCommand}


class NestedCommandGroup(BaseCommandGroup):
    """Nested command group for testing."""

    name = "nested"
    help = "Nested command group"
    commands = {"dummy": DummyCommand}


class ParentNestedCommandGroup(BaseCommandGroup):
    """Parent command group with nested subcommands."""

    name = "parent"
    help = "Parent command group"
    commands = {"nested": NestedCommandGroup}


def test_base_command_group_setup_parser() -> None:
    """BaseCommandGroup should set up parser with commands."""
    parent_parser = argparse.ArgumentParser()
    subparsers = parent_parser.add_subparsers(dest="command")

    group = TestCommandGroup()
    group.setup_parser(subparsers)

    # Parse args to verify command was added
    args = parent_parser.parse_args(["test", "dummy", "--dummy-arg", "value"])
    assert args.command == "test"
    assert args.test_command == "dummy"
    assert args.dummy_arg == "value"
    assert hasattr(args, "func")
    assert hasattr(args, "requires_database")
    assert args.requires_database is False


def test_base_command_group_calls_add_arguments() -> None:
    """BaseCommandGroup should call add_arguments on command instances."""
    parent_parser = argparse.ArgumentParser()
    subparsers = parent_parser.add_subparsers(dest="command")

    group = TestCommandGroup()
    group.setup_parser(subparsers)

    # Verify arguments were added
    args = parent_parser.parse_args(["test", "dummy", "--dummy-arg", "test-value"])
    assert args.dummy_arg == "test-value"


def test_base_command_group_sets_defaults() -> None:
    """BaseCommandGroup should set func and requires_database defaults."""
    parent_parser = argparse.ArgumentParser()
    subparsers = parent_parser.add_subparsers(dest="command")

    group = TestCommandGroup()
    group.setup_parser(subparsers)

    args = parent_parser.parse_args(["test", "dummy"])
    assert hasattr(args, "func")
    assert callable(args.func)
    assert hasattr(args, "requires_database")
    assert isinstance(args.requires_database, bool)


def test_base_command_group_supports_nested_groups() -> None:
    """BaseCommandGroup should support nested command groups."""
    parent_parser = argparse.ArgumentParser()
    subparsers = parent_parser.add_subparsers(dest="command")

    group = ParentNestedCommandGroup()
    group.setup_parser(subparsers)

    args = parent_parser.parse_args(["parent", "nested", "dummy", "--dummy-arg", "value"])
    assert args.command == "parent"
    assert args.parent_command == "nested"
    assert args.nested_command == "dummy"
    assert args.dummy_arg == "value"


class DummyLeafCommand(BaseLeafCommand):
    """Dummy top-level leaf command for testing."""

    name = "leaf"
    help = "Dummy leaf command"
    requires_database = False

    def add_arguments(self, parser: argparse.ArgumentParser) -> None:
        """Add dummy leaf arguments."""
        parser.add_argument("value", type=str)

    def handle(self, args: argparse.Namespace) -> bool:
        """Handle dummy leaf command."""
        return args.value == "ok"


def test_base_leaf_command_setup_parser() -> None:
    """BaseLeafCommand should register a top-level leaf command."""
    parent_parser = argparse.ArgumentParser()
    subparsers = parent_parser.add_subparsers(dest="command")

    command = DummyLeafCommand()
    command.setup_parser(subparsers)

    args = parent_parser.parse_args(["leaf", "ok"])
    assert args.command == "leaf"
    assert args.value == "ok"
    assert hasattr(args, "func")
    assert hasattr(args, "requires_database")
    assert args.requires_database is False
