"""Generate a JSON Schema snapshot of LiteLLM's model catalog entry contract.

This is a one-shot, manually-run tool, not part of the generate pipeline: the
LiteLLM source tree lives outside this repository (a local checkout passed
via --source), so CI cannot regenerate this artifact. Re-run manually after
bumping the reference LiteLLM checkout and diff the output against
filomesa/infrastructure/providers/litellm_context_catalog.py.

Unlike generate_llama_swap_models_schema.py, no source parsing or
transformation is needed: LiteLLM already distributes a finished JSON Schema
(model_prices_and_context_window.schema.json). This script extracts its
``$defs.modelEntry`` definition verbatim and records source provenance in
``_meta``. ``modelEntry`` holds the capability-related fields
(``supports_vision``, ``supports_audio_input``, ``supports_audio_output``,
plus nearby fields such as ``supports_image_input``, ``supported_modalities``
and ``supported_output_modalities``) that litellm_context_catalog.py's
_LiteLLMModelEntry does not parse yet. Which of those fields capability
resolution should consume is a design decision of the follow-up wiring task,
not of this snapshot; all of them are kept as-is.

The output records the LiteLLM source commit hash it was generated from
(_meta.source_repo_commit), so drift between this snapshot and a newer
LiteLLM release is visible by diffing that hash rather than only trusting
prose comments.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, cast

from pydantic import BaseModel, Field, ValidationError

from scripts.packages.git_metadata import git_commit_hash as _git_commit_hash


class _LiteLLMSchemaDefs(BaseModel):
    """The ``$defs`` section of the upstream schema; only modelEntry is consumed."""

    model_entry: dict[str, Any] = Field(alias="modelEntry")


class _LiteLLMUpstreamSchema(BaseModel):
    """I/O-boundary shape of model_prices_and_context_window.schema.json.

    Only the parts this generator consumes are modeled; everything else
    (title, top-level catalog map) is intentionally ignored.
    """

    defs: _LiteLLMSchemaDefs = Field(alias="$defs")


def _assert_self_contained(definition: object, path: str = "$defs.modelEntry") -> None:
    """Raise if the extracted definition references any other schema location.

    Only the modelEntry definition is stored in the snapshot, so a $ref
    pointing at a sibling definition would dangle in the output and silently
    drop the referenced contract. Failing here makes that upstream change
    visible at generation time instead of shipping a broken snapshot.
    """
    if isinstance(definition, dict):
        for key, value in cast(dict[str, object], definition).items():
            if key == "$ref":
                raise ValueError(
                    f"{path} contains a $ref ({value!r}); extracting modelEntry alone would lose the "
                    "referenced definition. Extend the snapshot to include it instead of copying verbatim."
                )
            _assert_self_contained(value, f"{path}.{key}")
    elif isinstance(definition, list):
        for index, value in enumerate(cast(list[object], definition)):
            _assert_self_contained(value, f"{path}[{index}]")


def build_schema(source_dir: Path, schema_file_relpath: str) -> dict[str, Any]:
    try:
        upstream = _LiteLLMUpstreamSchema.model_validate_json((source_dir / schema_file_relpath).read_bytes())
    except ValidationError as exc:
        raise ValueError(
            f"{schema_file_relpath} does not define $defs.modelEntry as an object definition; "
            "the upstream LiteLLM schema layout has changed, update this generator."
        ) from exc
    model_entry = upstream.defs.model_entry
    _assert_self_contained(model_entry)

    return {
        "_meta": {
            "description": (
                "JSON Schema snapshot of LiteLLM's model catalog entry contract, extracted verbatim from "
                "$defs.modelEntry of model_prices_and_context_window.schema.json via "
                "scripts/generate/schemas/generate_litellm_catalog_schema.py. Only that modelEntry "
                "definition is stored here; the upstream schema's top-level catalog map shape is not part "
                "of this snapshot. Manually maintained: re-run after upgrading the reference LiteLLM "
                "checkout and diff against litellm_context_catalog.py."
            ),
            "source_repo_commit": _git_commit_hash(source_dir),
            "source_files": {
                "schema": schema_file_relpath,
            },
        },
        "$defs": {
            "modelEntry": model_entry,
        },
    }


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Generate a JSON Schema snapshot of LiteLLM's model catalog entry contract."
    )
    parser.add_argument(
        "--source",
        type=Path,
        required=True,
        help="Path to a local LiteLLM git checkout (e.g. ~/3rd/litellm).",
    )
    parser.add_argument(
        "--schema-file",
        default="model_prices_and_context_window.schema.json",
        help="Path to the upstream JSON Schema relative to --source "
        "(default: model_prices_and_context_window.schema.json).",
    )
    parser.add_argument(
        "--output",
        type=Path,
        required=True,
        help="Output JSON Schema file path.",
    )
    return parser.parse_args()


def main() -> int:
    args = _parse_args()
    schema = build_schema(args.source, args.schema_file)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(schema, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Wrote {args.output} (source commit {schema['_meta']['source_repo_commit']})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
