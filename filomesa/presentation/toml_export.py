"""Backend TOML serialization for portable chat export documents.

Serializes ChatPortableDocument.model_dump(mode="json") output (nested dicts,
arrays of dicts, arrays of scalars, strings, ints, floats, bools, and None) to
TOML using tomlkit. Output is required to be valid TOML (round-trips through
tomllib), not to match the frontend's smol-toml based serializer byte for
byte: JS Number.prototype.toString() and Python's float formatting diverge at
the exponential-notation thresholds, so a hand-rolled parity serializer
cannot converge (see 01-00.rev2.claude.md).

Strings containing a newline are converted to tomlkit multiline basic string
items before serialization, rather than swapped for placeholder text and
patched back into the rendered output afterwards: a placeholder/replace pass
corrupts any other field whose value happens to match the placeholder text
(see 01-00.rev3.claude.md).
"""

import tomlkit
from tomlkit.items import String, StringType

from filomesa.domain.value_objects.json_types import JsonObject, JsonValue


def _drop_none(data: JsonValue) -> JsonValue:
    if isinstance(data, dict):
        return {key: _drop_none(value) for key, value in data.items() if value is not None}
    if isinstance(data, list):
        return [_drop_none(item) for item in data]
    return data


type _TomlValue = str | int | float | bool | String | list["_TomlValue"] | dict[str, "_TomlValue"]


def _to_toml_value(data: JsonValue) -> _TomlValue:
    if isinstance(data, str):
        if "\n" not in data:
            return data
        return String.from_raw(data, type_=StringType.MLB)
    if isinstance(data, list):
        return [_to_toml_value(item) for item in data]
    if isinstance(data, dict):
        return {key: _to_toml_value(value) for key, value in data.items()}
    assert data is not None, "_to_toml_value received None; call _drop_none first"
    return data


def format_toml_with_multiline_strings(data: JsonObject) -> str:
    """Serialize a JSON-shaped dict (as produced by model_dump(mode="json")) to TOML.

    Strings containing a newline are rendered as TOML multi-line basic
    strings (triple-quoted) for readability, since tomlkit's default output
    for such strings is a single-line string with an escaped "\\n".
    """
    without_none = _drop_none(data)
    assert isinstance(without_none, dict)

    toml_ready = _to_toml_value(without_none)
    assert isinstance(toml_ready, dict)

    return tomlkit.dumps(toml_ready).rstrip()
