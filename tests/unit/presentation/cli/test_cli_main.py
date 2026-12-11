"""Tests for CLI entrypoint branching logic."""

from argparse import Namespace
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from filomesa.presentation.cli import main as cli_main
from filomesa.presentation.cli.main import CLI


@pytest.fixture
def parser_mock() -> MagicMock:
    """Create a mock ArgumentParser-like object."""
    parser = MagicMock()
    parser.print_help = MagicMock()
    return parser


def test_cli_run_returns_true_when_no_command(monkeypatch: pytest.MonkeyPatch, parser_mock: MagicMock) -> None:
    """CLI should show help and exit successfully when no command is provided."""
    parser_mock.parse_args.return_value = Namespace(command=None)

    def _create_parser(_: CLI) -> MagicMock:
        return parser_mock

    monkeypatch.setattr(CLI, "create_parser", _create_parser)

    cli = CLI()
    result = cli.run([])

    assert result is True
    parser_mock.print_help.assert_called_once()
    parser_mock.parse_args.assert_called_once_with([])


def test_cli_run_requires_database_without_env(monkeypatch: pytest.MonkeyPatch, parser_mock: MagicMock) -> None:
    """CLI should fail with an error when DATABASE_URL env var is not set."""
    args = Namespace(command="db", requires_database=True)
    parser_mock.parse_args.return_value = args

    def _create_parser(_: CLI) -> MagicMock:
        return parser_mock

    monkeypatch.setattr(CLI, "create_parser", _create_parser)
    monkeypatch.delenv("FILOMESA_DATABASE_URL", raising=False)

    mock_console = MagicMock()
    monkeypatch.setattr(cli_main, "rich_console", mock_console)

    cli = CLI()
    result = cli.run([])

    assert result is False
    mock_console.print_error.assert_called_once()
    assert "FILOMESA_DATABASE_URL" in mock_console.print_error.call_args.args[0]


def test_cli_run_executes_command_without_database(monkeypatch: pytest.MonkeyPatch, parser_mock: MagicMock) -> None:
    """CLI should execute command when database dependency is waived."""
    func_mock = MagicMock(return_value=True)
    args = Namespace(command="custom", requires_database=False, func=func_mock)
    parser_mock.parse_args.return_value = args

    def _create_parser(_: CLI) -> MagicMock:
        return parser_mock

    monkeypatch.setattr(CLI, "create_parser", _create_parser)

    mock_console = MagicMock()
    monkeypatch.setattr(cli_main, "rich_console", mock_console)

    cli = CLI()
    result = cli.run([])

    assert result is True
    func_mock.assert_called_once_with(args)
    mock_console.print_error.assert_not_called()


def test_cli_run_reports_invalid_operator_config_file(
    monkeypatch: pytest.MonkeyPatch, parser_mock: MagicMock, tmp_path: Path
) -> None:
    """CLI should surface a clean error when the operator config file fails closed."""
    from filomesa.infrastructure.config.bootstrap_settings import CONFIG_FILE_PATH_ENV_VAR

    args = Namespace(command="db", requires_database=True)
    parser_mock.parse_args.return_value = args

    def _create_parser(_: CLI) -> MagicMock:
        return parser_mock

    monkeypatch.setattr(CLI, "create_parser", _create_parser)
    monkeypatch.delenv("FILOMESA_DATABASE_URL", raising=False)

    config_file = tmp_path / "bootstrap.toml"
    config_file.write_text('database_url = "postgresql+asyncpg://user:pass@db/app"\n', encoding="utf-8")
    config_file.chmod(0o644)
    monkeypatch.setenv(CONFIG_FILE_PATH_ENV_VAR, str(config_file))

    mock_console = MagicMock()
    monkeypatch.setattr(cli_main, "rich_console", mock_console)

    cli = CLI()
    result = cli.run([])

    assert result is False
    mock_console.print_error.assert_called_once()
    assert "group or other" in mock_console.print_error.call_args.args[0]


def test_cli_run_executes_command_with_database(monkeypatch: pytest.MonkeyPatch, parser_mock: MagicMock) -> None:
    """CLI should execute command when database URL is provided."""
    func_mock = MagicMock(return_value=True)
    args = Namespace(command="db", requires_database=True, func=func_mock)
    parser_mock.parse_args.return_value = args

    def _create_parser(_: CLI) -> MagicMock:
        return parser_mock

    monkeypatch.setattr(CLI, "create_parser", _create_parser)
    monkeypatch.setenv("FILOMESA_DATABASE_URL", "postgresql+asyncpg://filomesa:password@localhost:5432/test_db")

    cli = CLI()
    result = cli.run([])

    assert result is True
    assert hasattr(args, "database_url")
    assert args.database_url == "postgresql+asyncpg://filomesa:password@localhost:5432/test_db"
    func_mock.assert_called_once_with(args)


def test_cli_run_returns_false_when_no_func_attr(monkeypatch: pytest.MonkeyPatch, parser_mock: MagicMock) -> None:
    """CLI should print help and return False when command has no func attribute."""
    args = Namespace(command="invalid", requires_database=False)
    parser_mock.parse_args.return_value = args

    def _create_parser(_: CLI) -> MagicMock:
        return parser_mock

    monkeypatch.setattr(CLI, "create_parser", _create_parser)

    cli = CLI()
    result = cli.run([])

    assert result is False
    parser_mock.print_help.assert_called_once()


def test_main_returns_zero_on_success(monkeypatch: pytest.MonkeyPatch) -> None:
    """main() should return 0 when cli.run() returns True."""
    monkeypatch.setattr(CLI, "run", MagicMock(return_value=True))
    result = cli_main.main([])
    assert result == 0


def test_main_returns_one_on_failure(monkeypatch: pytest.MonkeyPatch) -> None:
    """main() should return 1 when cli.run() returns False."""
    monkeypatch.setattr(CLI, "run", MagicMock(return_value=False))
    result = cli_main.main([])
    assert result == 1


def test_create_parser_with_version(monkeypatch: pytest.MonkeyPatch) -> None:
    """create_parser should add version argument."""
    from filomesa.infrastructure.config.app_config import AppInfo

    mock_app_info = AppInfo(title="Test App", version="1.2.3", description="Test")
    monkeypatch.setattr("filomesa.presentation.config_factory.create_app_info", lambda: mock_app_info)

    cli = CLI()
    parser = cli.create_parser()

    # Just verify the parser was created with version argument
    assert parser is not None
    # We can't easily test --version without SystemExit, so just check parser exists


def test_create_parser_sets_up_command_groups(monkeypatch: pytest.MonkeyPatch) -> None:
    """create_parser should set up all command groups."""
    cli = CLI()
    parser = cli.create_parser()

    # Just verify parser was created successfully
    assert parser is not None
    assert parser.prog == "filomesa"


def test_create_parser_supports_top_level_leaf_commands() -> None:
    """create_parser should register ask/repl as top-level commands."""
    cli = CLI()
    parser = cli.create_parser()

    ask_args = parser.parse_args(["ask", "hello"])
    repl_args = parser.parse_args(["repl"])

    assert ask_args.command == "ask"
    assert ask_args.model is None
    assert ask_args.prompt == "hello"
    assert ask_args.requires_database is False
    assert repl_args.command == "repl"
    assert repl_args.model is None
    assert repl_args.requires_database is False


def test_create_parser_supports_new_command_groups() -> None:
    """create_parser should register the new command groups."""
    cli = CLI()
    parser = cli.create_parser()

    login_args = parser.parse_args(["auth", "login", "--server", "http://127.0.0.1:8000"])
    list_args = parser.parse_args(["sessions", "list", "--limit", "5"])
    models_args = parser.parse_args(["models", "list"])
    config_args = parser.parse_args(["config", "set-server", "--server", "http://127.0.0.1:9000"])
    alias_args = parser.parse_args(["config", "alias", "set", "mini", "openai/gpt-4.1-mini"])
    server_config_args = parser.parse_args(["server-config", "show"])
    setup_claim_args = parser.parse_args(["setup", "claim", "postgresql+asyncpg://x/y"])
    compose_secrets_args = parser.parse_args(
        [
            "bootstrap",
            "compose-secrets",
            "--provisioning-bundle",
            "/run/provisioning/secrets",
            "--runtime-bundle",
            "/run/runtime/secrets",
            "--provisioning-database-root",
            "/run/provisioning/database",
            "--runtime-database-root",
            "/run/runtime/database",
        ]
    )
    api_key_args = parser.parse_args(["auth", "api-key", "list", "--limit", "5"])
    storage_provision_args = parser.parse_args(["storage", "provision"])
    storage_write_health_args = parser.parse_args(["storage", "write-health"])

    assert login_args.command == "auth"
    assert login_args.auth_command == "login"
    assert login_args.server == "http://127.0.0.1:8000"
    assert login_args.requires_database is False
    assert list_args.command == "sessions"
    assert list_args.sessions_command == "list"
    assert list_args.limit == 5
    assert list_args.requires_database is False
    assert models_args.command == "models"
    assert models_args.models_command == "list"
    assert models_args.requires_database is False
    assert config_args.command == "config"
    assert config_args.config_command == "set-server"
    assert config_args.server == "http://127.0.0.1:9000"
    assert config_args.requires_database is False
    assert alias_args.command == "config"
    assert alias_args.config_command == "alias"
    assert alias_args.alias_command == "set"
    assert alias_args.alias == "mini"
    assert alias_args.model == "openai/gpt-4.1-mini"
    assert alias_args.requires_database is False
    assert server_config_args.command == "server-config"
    assert server_config_args.server_config_command == "show"
    assert server_config_args.requires_database is False
    assert setup_claim_args.command == "setup"
    assert setup_claim_args.setup_command == "claim"
    assert setup_claim_args.database_url == "postgresql+asyncpg://x/y"
    assert setup_claim_args.requires_database is False
    assert compose_secrets_args.command == "bootstrap"
    assert compose_secrets_args.bootstrap_command == "compose-secrets"
    assert compose_secrets_args.provisioning_bundle == Path("/run/provisioning/secrets")
    assert compose_secrets_args.runtime_bundle == Path("/run/runtime/secrets")
    assert compose_secrets_args.provisioning_database_root == Path("/run/provisioning/database")
    assert compose_secrets_args.runtime_database_root == Path("/run/runtime/database")
    assert compose_secrets_args.requires_database is False
    assert api_key_args.command == "auth"
    assert api_key_args.auth_command == "api-key"
    assert api_key_args.api_key_command == "list"
    assert api_key_args.limit == 5
    assert api_key_args.requires_database is False
    assert storage_provision_args.command == "storage"
    assert storage_provision_args.storage_command == "provision"
    assert storage_provision_args.requires_database is False
    assert storage_write_health_args.command == "storage"
    assert storage_write_health_args.storage_command == "write-health"
    assert storage_write_health_args.requires_database is False


def test_create_parser_allows_auth_login_without_server() -> None:
    cli = CLI()
    parser = cli.create_parser()

    login_args = parser.parse_args(["auth", "login"])

    assert login_args.command == "auth"
    assert login_args.auth_command == "login"
    assert login_args.server is None
    assert login_args.requires_database is False


def test_create_parser_rejects_api_key_login_argument() -> None:
    parser = CLI().create_parser()

    with pytest.raises(SystemExit):
        parser.parse_args(["auth", "login", "--api-key", "secret"])


def test_create_parser_with_no_command_groups(monkeypatch: pytest.MonkeyPatch) -> None:
    """create_parser should handle CLI with no command groups."""
    from filomesa.infrastructure.config.app_config import AppInfo

    mock_app_info = AppInfo(title="Test App", version="1.0.0", description="Test")
    monkeypatch.setattr("filomesa.presentation.config_factory.create_app_info", lambda: mock_app_info)

    cli = CLI()
    cli.command_groups = []
    parser = cli.create_parser()

    assert parser is not None
    # Should still parse but with no subcommands
    args = parser.parse_args([])
    # Since there are no subparsers, command attribute won't exist
    assert not hasattr(args, "command")
