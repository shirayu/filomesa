"""Tests for backend TOML export serialization.

Backend TOML output is required to be valid TOML that round-trips back to
the original data (via tomllib, independent of the tomlkit encoder under
test), not to match the frontend's smol-toml based serializer byte for byte.
See 01-00.rev2.claude.md for why byte-for-byte parity with the frontend was
dropped as a requirement.
"""

import tomllib

from filomesa.domain.value_objects.json_types import JsonObject, JsonValue
from filomesa.presentation.toml_export import format_toml_with_multiline_strings


def _drop_none(data: JsonValue) -> JsonValue:
    if isinstance(data, dict):
        return {key: _drop_none(value) for key, value in data.items() if value is not None}
    if isinstance(data, list):
        return [_drop_none(item) for item in data]
    return data


class TestFormatTomlWithMultilineStrings:
    def test_drops_none_values(self) -> None:
        result = format_toml_with_multiline_strings({"a": 1, "b": None})
        assert result == "a = 1"

    def test_multiline_string_uses_triple_quotes(self) -> None:
        result = format_toml_with_multiline_strings({"message": "line1\nline2"})
        assert result == 'message = """line1\nline2"""'

    def test_array_of_objects_becomes_array_of_tables(self) -> None:
        result = format_toml_with_multiline_strings({"messages": [{"id": "a"}, {"id": "b"}]})
        assert result == '[[messages]]\nid = "a"\n\n[[messages]]\nid = "b"'

    def test_non_multiline_value_matching_old_placeholder_text_is_not_corrupted(self) -> None:
        # Regression for 01-00.rev3.claude.md: the previous placeholder/replace
        # implementation corrupted any non-multiline field whose value happened
        # to match the internal placeholder text used to mark multiline strings.
        document: JsonObject = {
            "a": "__TOML_MULTILINE_PLACEHOLDER_0__",
            "b": "line1\nline2",
        }

        toml_string = format_toml_with_multiline_strings(document)

        assert tomllib.loads(toml_string) == document

    def test_multiline_string_containing_triple_quotes_round_trips(self) -> None:
        document: JsonObject = {"message": 'has """ triple quotes\nand a newline'}

        toml_string = format_toml_with_multiline_strings(document)

        assert tomllib.loads(toml_string) == document

    def test_round_trips_through_tomllib_for_representative_document(self) -> None:
        document: JsonObject = {
            "export_info": {"format_version": "5.0", "exported_at": "2024-01-01T00:00:00Z"},
            "session": {"id": "11111111-1111-1111-1111-111111111111", "title": "Test", "revision": 1},
            "messages": [
                {
                    "id": "a",
                    "role": "user",
                    "parts": [{"id": "p1", "type": "text", "text": "Hello\nWorld"}],
                    "parent_chat_message_id": None,
                    "generation_request": {
                        "temperature": 0.7,
                        "top_p": 1.0,
                        "frequency_penalty": 0.0,
                        "presence_penalty": -2.0,
                    },
                },
                {
                    "id": "b",
                    "role": "assistant",
                    "parts": [
                        {"id": "p2", "type": "text", "text": "I'm doing well!"},
                        {"id": "p3", "type": "image", "media_asset_id": "asset-1"},
                    ],
                    "generation_result": None,
                },
            ],
            "workflow_execution_history": {"entries": [], "next_cursor": None},
            "non_bare_key": {"has space": "value"},
        }

        toml_string = format_toml_with_multiline_strings(document)
        parsed = tomllib.loads(toml_string)

        assert parsed == _drop_none(document)
