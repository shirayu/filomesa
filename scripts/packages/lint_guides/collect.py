"""Collect lint guide metadata and render generated artifacts."""

import json
import tomllib
from pathlib import Path
from typing import Any, cast

from pydantic import TypeAdapter

from scripts.packages.lint_guides.models import LintGuide, LintGuideCollection

ARTIFACT_PATH = Path("config/lint/guides.gen.json")
SCHEMA_PATH = Path("config/schema/lint-guide.schema.gen.json")
SIDECAR_PATTERNS: tuple[str, ...] = (
    "scripts/**/*.lint-guide.toml",
    "scripts/**/lint-guide.toml",
)


def iter_sidecar_paths(root: Path = Path(".")) -> tuple[Path, ...]:
    paths: set[Path] = set()
    for pattern in SIDECAR_PATTERNS:
        paths.update(root.glob(pattern))
    return tuple(sorted(paths))


def load_sidecar(path: Path) -> tuple[LintGuide, ...]:
    raw: Any = tomllib.loads(path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError(f"{path} must contain a TOML table")
    raw_table = cast(dict[str, Any], raw)
    guides = raw_table.get("guides")
    if not isinstance(guides, list):
        raise ValueError(f"{path} must contain [[guides]] entries")
    return tuple(LintGuide.model_validate(item) for item in cast(list[Any], guides))


def load_guides(root: Path = Path(".")) -> tuple[LintGuide, ...]:
    guides: list[LintGuide] = []
    for path in iter_sidecar_paths(root):
        guides.extend(load_sidecar(path))
    return tuple(guides)


def build_collection(root: Path = Path(".")) -> LintGuideCollection:
    return LintGuideCollection(guides=load_guides(root))


def render_artifact(collection: LintGuideCollection) -> str:
    return json.dumps(collection.model_dump(mode="json"), indent=2, sort_keys=True) + "\n"


def render_schema() -> str:
    schema = TypeAdapter(LintGuideCollection).json_schema()
    return json.dumps(schema, indent=2, sort_keys=True) + "\n"


def generate_artifacts(
    artifact_path: Path = ARTIFACT_PATH,
    schema_path: Path = SCHEMA_PATH,
    root: Path = Path("."),
) -> tuple[Path, Path]:
    collection = build_collection(root)
    artifact_path.parent.mkdir(parents=True, exist_ok=True)
    artifact_path.write_text(render_artifact(collection), encoding="utf-8")
    schema_path.parent.mkdir(parents=True, exist_ok=True)
    schema_path.write_text(render_schema(), encoding="utf-8")
    return artifact_path, schema_path


def check_artifacts(
    artifact_path: Path = ARTIFACT_PATH,
    schema_path: Path = SCHEMA_PATH,
    root: Path = Path("."),
) -> list[str]:
    try:
        collection = build_collection(root)
        expected_artifact = render_artifact(collection)
        expected_schema = render_schema()
    except (OSError, ValueError, TypeError) as error:
        return [f"LINTGUIDE001: {error}"]
    issues: list[str] = []
    if not artifact_path.exists():
        issues.append(f"LINTGUIDE001: missing artifact {artifact_path}")
    elif json.loads(artifact_path.read_text(encoding="utf-8")) != json.loads(expected_artifact):
        issues.append(f"LINTGUIDE001: stale artifact {artifact_path}")
    if not schema_path.exists():
        issues.append(f"LINTGUIDE001: missing artifact {schema_path}")
    elif json.loads(schema_path.read_text(encoding="utf-8")) != json.loads(expected_schema):
        issues.append(f"LINTGUIDE001: stale artifact {schema_path}")
    return issues
