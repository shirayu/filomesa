import argparse
from pathlib import Path
from typing import Any

from pydantic import BaseModel

from filomesa.domain.errors.codes import ValidationErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.infrastructure.console import rich_console
from filomesa.presentation.cli.base import BaseCommand


class SchemaCommand(BaseCommand):
    """Generate OpenAPI or export format schema."""

    name = "schema"
    help = "Generate OpenAPI or export format schema"
    requires_database = False

    def add_arguments(self, parser: argparse.ArgumentParser) -> None:
        """Add schema command arguments."""
        parser.add_argument("--format", choices=["json", "yaml"], default="json", help="Output format (default: json)")
        parser.add_argument("--output", "-o", type=str, help="Output file path (default: stdout)")
        parser.add_argument(
            "--export-schema",
            type=str,
            metavar="SCHEMA_NAME",
            help="Generate export format JSON schema for specified schema (e.g., ChatPortableDocument, ExportInfo)",
        )
        parser.add_argument(
            "--setup",
            action="store_true",
            help="Generate the setup-only server OpenAPI schema",
        )
        parser.add_argument(
            "--list-schemas",
            action="store_true",
            help="List available export schema names",
        )

    def handle(self, args: argparse.Namespace) -> bool:
        """Handle schema generation."""
        schema_mapping = self._get_schema_mapping()

        try:
            if args.list_schemas:
                return self._list_schemas(schema_mapping)

            content = self._build_schema_content(args, schema_mapping)
            self._write_output(args.output, content)
            return True
        except Exception as e:
            rich_console.print_error(f"Failed to generate schema: {e}", title="Schema Generation Error")
            return False

    def _get_schema_mapping(self) -> dict[str, type[BaseModel]]:
        from filomesa.presentation.schemas.export import ChatPortableDocument, ExportInfo
        from filomesa.presentation.schemas.responses.chat import (
            ChatMessageResponse,
            ChatSessionResponse,
        )

        return {
            "ChatPortableDocument": ChatPortableDocument,
            "ExportInfo": ExportInfo,
            "ChatSessionResponse": ChatSessionResponse,
            "ChatMessageResponse": ChatMessageResponse,
        }

    def _list_schemas(self, mapping: dict[str, type[BaseModel]]) -> bool:
        rich_console.print_header("Available Export Schemas", "")
        for schema_name, schema_class in mapping.items():
            description = schema_class.__doc__ or "No description available"
            rich_console.print_info(f"  - {schema_name}: {description.strip()}")
        return True

    def _build_schema_content(self, args: argparse.Namespace, mapping: dict[str, type[BaseModel]]) -> str:
        schema = self._select_schema(args, mapping)
        if args.format == "yaml":
            import yaml

            return yaml.dump(schema, default_flow_style=False, sort_keys=False)  # pyright: ignore[reportUnknownMemberType]  # PyYAML's generated stubs leave dump overload details unknown.

        import json

        return json.dumps(schema, indent=2, ensure_ascii=False)

    def _select_schema(self, args: argparse.Namespace, mapping: dict[str, type[BaseModel]]) -> dict[str, Any]:
        if args.export_schema:
            schema_name = args.export_schema
            if schema_name not in mapping:
                available = ", ".join(mapping.keys())
                rich_console.print_error(
                    f"Unknown schema name: {schema_name}\nAvailable schemas: {available}",
                    title="Invalid Schema Name",
                )
                raise AppException(ValidationErrorCode.FIELD_INVALID, "Invalid schema name provided")

            schema_class = mapping[schema_name]
            return schema_class.model_json_schema()

        if getattr(args, "setup", False):
            from filomesa.presentation.setup_server.app_factory import create_setup_app

            return create_setup_app(database_url="postgresql+asyncpg://schema.invalid/schema").openapi()

        from filomesa.presentation.app_factory import create_schema_app

        app = create_schema_app()
        return app.openapi()

    def _write_output(self, output: str | None, content: str) -> None:
        if output:
            output_path = Path(output)
            output_path.parent.mkdir(parents=True, exist_ok=True)
            output_path.write_text(content, encoding="utf-8")
            rich_console.print_success(f"Schema written to {output_path}")
            return

        import sys

        sys.stdout.write(content)
        sys.stdout.flush()
