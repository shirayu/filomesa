"""Loading-heartbeat detection against frames captured from real llama-swap releases."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from openai._models import construct_type
from openai.types.chat import ChatCompletionChunk

from filomesa.infrastructure.providers.streaming_events import is_model_loading_chunk, model_loading_message

_FIXTURE_DIR = Path("tests/fixtures/llama_swap_loading_stream")


def _load(name: str) -> dict[str, Any]:
    return json.loads((_FIXTURE_DIR / name).read_text(encoding="utf-8"))


def _chunks(name: str) -> list[ChatCompletionChunk]:
    chunks: list[ChatCompletionChunk] = []
    for frame in _load(name)["frames"]:
        chunk = construct_type(value=frame, type_=ChatCompletionChunk)
        assert isinstance(chunk, ChatCompletionChunk)
        chunks.append(chunk)
    return chunks


def test_fixture_inventory_and_version_matrix_are_closed() -> None:
    manifest = _load("manifest.json")

    assert manifest["fixture_files"] == ["v279.json", "v280.json"]
    assert {path.name for path in _FIXTURE_DIR.glob("*.json")} == {"manifest.json", "v279.json", "v280.json"}
    assert [(row["release"], row["loading_chunk_has_object"]) for row in manifest["version_matrix"]] == [
        ("v279", False),
        ("v280", True),
    ]
    for release in ("v279", "v280"):
        assert _load(f"{release}.json")["_meta"]["release"] == release


@pytest.mark.parametrize(("name", "has_object"), [("v279.json", False), ("v280.json", True)])
def test_captured_frames_match_the_documented_object_difference(name: str, has_object: bool) -> None:
    frames = _load(name)["frames"]

    assert len(frames) > 1
    assert all(("object" in frame) is has_object for frame in frames)
    assert all("id" not in frame and "model" not in frame for frame in frames)


@pytest.mark.parametrize("name", ["v279.json", "v280.json"])
def test_every_captured_frame_is_a_loading_chunk(name: str) -> None:
    assert all(is_model_loading_chunk(chunk) for chunk in _chunks(name))


@pytest.mark.parametrize("name", ["v279.json", "v280.json"])
def test_captured_frames_carry_the_banner_text_as_loading_messages(name: str) -> None:
    text = "".join(model_loading_message(chunk) or "" for chunk in _chunks(name))

    assert "llama-swap loading model: test-model" in text
    assert text.endswith("Queue position: #2")
