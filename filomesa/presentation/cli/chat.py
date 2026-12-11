import argparse

from filomesa.domain.errors.codes import ProviderErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.content_part_operations import extract_display_text
from filomesa.infrastructure.console import rich_console
from filomesa.presentation.cli.base import BaseCommand, BaseCommandGroup, BaseLeafCommand
from filomesa.presentation.cli.chat_runtime import ChatConversationRuntime, ConversationState
from filomesa.presentation.cli.common import (
    create_api_client,
    create_settings_store,
    print_cli_error,
    require_authenticated_auth_state,
)
from filomesa.presentation.cli.settings import CLISettings


def _resolve_cli_model(model_value: str | None, settings: CLISettings) -> str:
    candidate = model_value if model_value is not None else settings.default_model
    resolved = settings.resolve_model_reference(candidate)
    if resolved is None:
        raise AppException(
            ProviderErrorCode.MODEL_SELECTION_REQUIRED,
            message="Model is required. Pass `--model ...` or run `filomesa config set default_model ...`.",
        )
    return resolved


class AskCommand(BaseLeafCommand):
    """Execute a single chat turn."""

    name = "ask"
    help = "Send one prompt to the configured server"
    requires_database = False

    def add_arguments(self, parser: argparse.ArgumentParser) -> None:
        """Add ask arguments."""
        parser.add_argument("prompt", type=str, help="Prompt text")
        parser.add_argument("--model", type=str, help="Model identifier or configured alias")
        parser.add_argument("--temp", action="store_true", help="Do not persist the conversation")
        parser.add_argument("--session-id", type=str, help="Append to an existing saved session")

    def handle(self, args: argparse.Namespace) -> bool:
        """Handle ask command."""
        try:
            settings = create_settings_store().load() or CLISettings()
            resolved_model = _resolve_cli_model(args.model, settings)
            auth_state = require_authenticated_auth_state()
            client = create_api_client(auth_state)
            runtime = ChatConversationRuntime(client)
            state = runtime.load_state(args.session_id) if args.session_id is not None else runtime.create_state()
            assistant_text, assistant_metadata = runtime.stream_completion(
                model=resolved_model,
                messages=[*state.completion_messages(), {"role": "user", "content": args.prompt}],
            )

            if not args.temp:
                state = runtime.save_turn(
                    state=state,
                    prompt=args.prompt,
                    assistant_text=assistant_text,
                    assistant_metadata=assistant_metadata,
                )
                assert state.session_id is not None
                rich_console.print_info(f"Saved session: {state.session_id}")
        except AppException as exc:
            print_cli_error(exc, title="Ask Failed")
            return False

        return True


class ReplCommand(BaseLeafCommand):
    """Execute an interactive chat loop."""

    name = "repl"
    help = "Start an interactive chat session"
    requires_database = False

    def add_arguments(self, parser: argparse.ArgumentParser) -> None:
        """Add repl arguments."""
        parser.add_argument("--model", type=str, help="Model identifier or configured alias")
        parser.add_argument("--temp", action="store_true", help="Do not persist the conversation")
        parser.add_argument("--session-id", type=str, help="Resume an existing saved session")

    def handle(self, args: argparse.Namespace) -> bool:
        """Handle repl command."""
        if args.temp and args.session_id is not None:
            rich_console.print_error("`--temp` cannot be used together with `--session-id`.", title="Repl Failed")
            return False

        try:
            settings = create_settings_store().load() or CLISettings()
            resolved_model = _resolve_cli_model(args.model, settings)
            runtime, state = self._create_runtime_and_state(args)
        except AppException as exc:
            print_cli_error(exc, title="Repl Failed")
            return False

        if state.session_id is not None:
            rich_console.print_info(f"Resumed session: {state.session_id}")

        while True:
            prompt = self._read_prompt()
            if prompt is None:
                return True
            if not prompt:
                continue
            if self._is_exit_command(prompt):
                rich_console.print_info("REPL ended.")
                return True

            try:
                state = self._run_turn(
                    runtime=runtime,
                    state=state,
                    model=resolved_model,
                    prompt=prompt,
                    temp=args.temp,
                )
            except AppException as exc:
                print_cli_error(exc, title="Repl Failed")
                return False

    @staticmethod
    def _create_runtime_and_state(args: argparse.Namespace) -> tuple[ChatConversationRuntime, ConversationState]:
        auth_state = require_authenticated_auth_state()
        client = create_api_client(auth_state)
        runtime = ChatConversationRuntime(client)
        state = runtime.load_state(args.session_id) if args.session_id is not None else runtime.create_state()
        return runtime, state

    @staticmethod
    def _read_prompt() -> str | None:
        try:
            return rich_console.get_input("You").strip()
        except EOFError, KeyboardInterrupt:
            rich_console.print_plain("")
            rich_console.print_info("REPL ended.")
            return None

    @staticmethod
    def _is_exit_command(prompt: str) -> bool:
        return prompt in {"exit", "quit", "/exit", "/quit"}

    @staticmethod
    def _run_turn(
        *, runtime: ChatConversationRuntime, state: ConversationState, model: str, prompt: str, temp: bool
    ) -> ConversationState:
        assistant_text, assistant_metadata = runtime.stream_completion(
            model=model,
            messages=[*state.completion_messages(), {"role": "user", "content": prompt}],
        )
        if temp:
            return state
        return runtime.save_turn(
            state=state,
            prompt=prompt,
            assistant_text=assistant_text,
            assistant_metadata=assistant_metadata,
        )


class ListSessionsCommand(BaseCommand):
    """List saved chat sessions."""

    name = "list"
    help = "List saved chat sessions"
    requires_database = False

    def add_arguments(self, parser: argparse.ArgumentParser) -> None:
        """Add sessions list arguments."""
        parser.add_argument("--limit", type=int, default=20, help="Maximum number of sessions to display")
        parser.add_argument("--offset", type=int, default=0, help="Pagination offset")

    def handle(self, args: argparse.Namespace) -> bool:
        """Handle sessions list command."""
        try:
            auth_state = require_authenticated_auth_state()
            client = create_api_client(auth_state)
            runtime = ChatConversationRuntime(client)
            sessions = runtime.list_sessions(offset=args.offset, limit=args.limit)
        except AppException as exc:
            print_cli_error(exc, title="Sessions List Failed")
            return False

        rich_console.print_header("Saved Sessions", subtitle="saved authentication profile")
        if not sessions:
            rich_console.print_info("No saved sessions found.")
            return True

        for session in sessions:
            title = session.title or "(untitled)"
            rich_console.print_table_row(str(session.id), title)

        return True


class ShowSessionCommand(BaseCommand):
    """Show a saved chat session."""

    name = "show"
    help = "Show a saved chat session"
    requires_database = False

    def add_arguments(self, parser: argparse.ArgumentParser) -> None:
        """Add sessions show arguments."""
        parser.add_argument("--session-id", required=True, type=str, help="Session identifier")

    def handle(self, args: argparse.Namespace) -> bool:
        """Handle sessions show command."""
        try:
            auth_state = require_authenticated_auth_state()
            client = create_api_client(auth_state)
            runtime = ChatConversationRuntime(client)
            _, _, messages = runtime.fetch_session_history(args.session_id)
        except AppException as exc:
            print_cli_error(exc, title="Sessions Show Failed")
            return False

        rich_console.print_header("Saved Session", subtitle=args.session_id)
        for message in messages:
            rich_console.print_table_row(message.role.value, extract_display_text(message.parts))
        return True


class SessionCommands(BaseCommandGroup):
    """Saved session CLI commands."""

    name = "sessions"
    help = "Saved session commands"
    commands = {
        "list": ListSessionsCommand,
        "show": ShowSessionCommand,
    }
