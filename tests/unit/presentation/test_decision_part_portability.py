"""Decision parts survive the portable export formats, including the TOML path that drops null values."""

import json
import tomllib
from pathlib import Path
from typing import Any

import pytest

from filomesa.domain.value_objects.content_part import DecisionInputPart
from filomesa.domain.value_objects.content_part_operations import parse_content_part
from filomesa.presentation.toml_export import format_toml_with_multiline_strings

_EXAMPLES: list[dict[str, Any]] = json.loads(
    (Path(__file__).resolve().parents[2] / "fixtures" / "decision_summary" / "examples.json").read_text("utf-8")
)


@pytest.mark.parametrize("example", _EXAMPLES, ids=[example["name"] for example in _EXAMPLES])
@pytest.mark.parametrize("key", ["input", "output"])
def test_part_round_trips_through_toml_export(example: dict[str, Any], key: str) -> None:
    part = parse_content_part(example[key])

    toml_text = format_toml_with_multiline_strings({"parts": [part.model_dump(mode="json")]})
    restored = parse_content_part(tomllib.loads(toml_text)["parts"][0])

    assert restored == part


def test_choice_options_without_description_keep_their_keys_through_toml() -> None:
    part = parse_content_part(
        {
            "type": "decision_input",
            "model": "llama/decider",
            "state": "s",
            "questions": {
                "q": {
                    "type": "choice",
                    "instructions": "Pick",
                    "options": [{"name": "a"}, {"name": "b", "description": "second"}],
                },
            },
        }
    )
    assert isinstance(part, DecisionInputPart)

    toml_text = format_toml_with_multiline_strings({"parts": [part.model_dump(mode="json")]})
    restored = parse_content_part(tomllib.loads(toml_text)["parts"][0])

    assert isinstance(restored, DecisionInputPart)
    assert restored.model_dump(mode="json")["questions"]["q"]["options"] == [
        {"name": "a", "description": ""},
        {"name": "b", "description": "second"},
    ]
