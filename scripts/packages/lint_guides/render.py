"""Render generated lint guide metadata for humans and agents."""

import argparse
import json
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from rich.markup import escape

from filomesa.infrastructure.console import rich_console
from scripts.packages.lint_guides.collect import ARTIFACT_PATH
from scripts.packages.lint_guides.models import LintGuide, LintGuideAudience, LintGuideCollection, LintGuidePriority


def load_collection(path: Path = ARTIFACT_PATH) -> LintGuideCollection:
    raw: Any = json.loads(path.read_text(encoding="utf-8"))
    return LintGuideCollection.model_validate(raw)


def select_guides(
    collection: LintGuideCollection,
    *,
    variant: str,
    category: str | None = None,
    priority: str | None = None,
) -> list[LintGuide]:
    guides = list(collection.guides)
    if variant == "agent":
        guides = [
            guide
            for guide in guides
            if LintGuideAudience.AGENT in guide.audiences
            and guide.priority in {LintGuidePriority.CRITICAL, LintGuidePriority.HIGH}
        ]
    elif variant != "full":
        raise ValueError(f"unsupported variant: {variant}")
    if category is not None:
        guides = [guide for guide in guides if guide.category.value == category]
    if priority is not None:
        guides = [guide for guide in guides if guide.priority.value == priority]
    return sorted(guides, key=lambda guide: (guide.category.value, guide.priority.value, guide.id))


def render_agent(guides: list[LintGuide]) -> str:
    if not guides:
        return ""
    return "\n".join(f"- {guide.summary}" for guide in guides) + "\n"


def _toml_string(value: str) -> str:
    return json.dumps(value)


def _toml_array(values: Sequence[object]) -> str:
    rendered: list[str] = []
    for value in values:
        if isinstance(value, Path):
            rendered.append(_toml_string(str(value)))
        elif isinstance(value, str):
            rendered.append(_toml_string(value))
        else:
            rendered.append(_toml_string(str(value)))
    return "[" + ", ".join(rendered) + "]"


def render_full_toml(collection: LintGuideCollection, guides: list[LintGuide]) -> str:
    registered_scripts = sorted({str(guide.source) for guide in guides})
    registered_tasks = sorted({guide.task for guide in guides})
    lines = [
        f"schema_version = {collection.schema_version}",
        f"registered_scripts = {_toml_array(registered_scripts)}",
        f"registered_tasks = {_toml_array(registered_tasks)}",
        "",
    ]
    for guide in guides:
        lines.append("[[guides]]")
        lines.append(f"id = {_toml_string(guide.id)}")
        lines.append(f"source = {_toml_string(str(guide.source))}")
        lines.append(f"task = {_toml_string(guide.task)}")
        lines.append(f"category = {_toml_string(guide.category.value)}")
        lines.append(f"priority = {_toml_string(guide.priority.value)}")
        lines.append(f"audiences = {_toml_array([audience.value for audience in guide.audiences])}")
        lines.append(f"title = {_toml_string(guide.title)}")
        lines.append(f"summary = {_toml_string(guide.summary)}")
        lines.append(f"docs = {_toml_array(list(guide.docs))}")
        lines.append(f"checks = {_toml_array(list(guide.checks))}")
        lines.append(f"tags = {_toml_array(list(guide.tags))}")
        lines.append("")
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description="Render lint guide metadata.")
    parser.add_argument("--artifact-path", type=Path, default=ARTIFACT_PATH)
    parser.add_argument("--variant", choices=("agent", "full"), default="agent")
    parser.add_argument("--category")
    parser.add_argument("--priority")
    args = parser.parse_args()
    try:
        collection = load_collection(args.artifact_path)
        guides = select_guides(collection, variant=args.variant, category=args.category, priority=args.priority)
    except (OSError, ValueError, TypeError) as error:
        rich_console.print_error(str(error))
        return 1
    if args.variant == "agent":
        output = render_agent(guides)
    else:
        output = render_full_toml(collection, guides)
    rich_console.console.print(escape(output), end="", soft_wrap=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
