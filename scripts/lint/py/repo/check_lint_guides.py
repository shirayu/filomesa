"""Validate lint guide metadata and generated artifacts."""

import argparse
import re
import sys
from pathlib import Path
from typing import Any, cast

import yaml

from filomesa.infrastructure.console import rich_console
from scripts.packages.lint_guides.collect import (
    ARTIFACT_PATH,
    SCHEMA_PATH,
    build_collection,
    check_artifacts,
    iter_sidecar_paths,
    load_sidecar,
)
from scripts.packages.lint_guides.models import LintGuide, LintGuideAudience, LintGuideCollection, LintGuidePriority
from scripts.packages.lint_guides.render import render_agent, select_guides
from scripts.packages.task_contracts.taskfile_includes import load_flattened_tasks

TASKFILES: dict[str, tuple[Path, str]] = {
    "build": (Path("taskfiles/Taskfile.build.yml"), "build"),
    "lint": (Path("taskfiles/Taskfile.lint.yml"), "lint"),
    "tool": (Path("taskfiles/Taskfile.tool.yml"), "tool"),
}

# regex: justified - matches an inline `scripts/.../file.py|ts|js` path reference inside guide text
SCRIPT_PATH_PATTERN = re.compile(r"scripts/[A-Za-z0-9_./-]+\.(?:py|ts|js)")

AGENTS_MD_PATH = Path("AGENTS.md")
AGENTS_MD_SECTION_NAME = "Key Lint Rules"
# regex: justified - extracts the full "## Key Lint Rules" markdown section body up to the next heading
AGENTS_MD_SECTION_PATTERN = re.compile(rf"^## {AGENTS_MD_SECTION_NAME}\n(.*?)(?=\n## |\Z)", re.DOTALL | re.MULTILINE)
# regex: justified - matches each markdown bullet line within the extracted section
AGENTS_MD_BULLET_PATTERN = re.compile(r"^- .*$", re.MULTILINE)
GUIDE_ROOT = Path("scripts/lint/guides")


def _load_yaml(path: Path) -> dict[str, Any]:
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    return cast(dict[str, Any], raw) if isinstance(raw, dict) else {}


def _task_names(root: Path) -> set[str]:
    names: set[str] = set()
    for _, (path, prefix) in TASKFILES.items():
        for task in load_flattened_tasks(root / path):
            names.add(f"{prefix}:{task}")
    return names


def _taskfile_vars(root: Path) -> dict[str, str]:
    data = _load_yaml(root / "taskfiles/Taskfile.vars.yml")
    raw_vars = data.get("vars")
    if not isinstance(raw_vars, dict):
        return {}
    return {key: value for key, value in cast(dict[str, Any], raw_vars).items() if isinstance(value, str)}


def _render_task_template(value: str, variables: dict[str, str]) -> str:
    rendered = value
    previous = None
    while previous != rendered:
        previous = rendered
        for key, replacement in variables.items():
            rendered = rendered.replace(f"{{{{.{key}}}}}", replacement)
    return rendered.replace("{{.ROOT_DIR}}/", "").replace("{{.ROOT_DIR}}", ".")


def _lint_script_sources(root: Path) -> set[Path]:
    variables = _taskfile_vars(root)
    tasks = load_flattened_tasks(root / "taskfiles/Taskfile.lint.yml")
    sources: set[Path] = set()
    for body in tasks.values():
        if not isinstance(body, dict):
            continue
        body_dict = cast(dict[str, Any], body)
        commands = body_dict.get("cmds")
        if not isinstance(commands, list):
            continue
        for command in cast(list[Any], commands):
            command_text = cast(dict[str, Any], command).get("cmd", "") if isinstance(command, dict) else command
            if not isinstance(command_text, str):
                continue
            rendered = _render_task_template(command_text, variables)
            for match in SCRIPT_PATH_PATTERN.finditer(rendered):
                source = Path(match.group(0))
                if (root / source).exists():
                    sources.add(source)
    return sources


def _validate_docs(root: Path, guide: LintGuide) -> list[str]:
    return [f"LINTGUIDE002: {guide.id} references missing doc {doc}" for doc in guide.docs if not (root / doc).exists()]


def _validate_tasks(guide: LintGuide, task_names: set[str]) -> list[str]:
    issues: list[str] = []
    for task in (guide.task, *guide.checks):
        if task not in task_names:
            issues.append(f"LINTGUIDE003: {guide.id} references missing task {task}")
    return issues


def _validate_sources(root: Path, guides: tuple[LintGuide, ...]) -> list[str]:
    issues: list[str] = []
    guide_sources = {guide.source for guide in guides}
    for guide in guides:
        if not (root / guide.source).exists():
            issues.append(f"LINTGUIDE006: {guide.id} references missing source {guide.source}")
    missing = sorted(_lint_script_sources(root) - guide_sources)
    for source in missing:
        issues.append(f"LINTGUIDE006: lint script source {source} has no guide")
    return issues


def _validate_category_link(guide: LintGuide) -> list[str]:
    task_namespaces = {guide.task.split(":", maxsplit=2)[1]}
    task_namespaces.update(check.split(":", maxsplit=2)[1] for check in guide.checks)
    if guide.category.value not in task_namespaces:
        return [f"LINTGUIDE004: {guide.id} category does not match task/check namespaces"]
    return []


def _validate_agent_variant(guides: tuple[LintGuide, ...]) -> list[str]:
    agent_guides = [
        guide
        for guide in guides
        if LintGuideAudience.AGENT in guide.audiences
        and guide.priority in {LintGuidePriority.CRITICAL, LintGuidePriority.HIGH}
    ]
    return [] if agent_guides else ["LINTGUIDE005: agent variant must not be empty"]


def _validate_agent_summaries(guides: tuple[LintGuide, ...]) -> list[str]:
    issues: list[str] = []
    forbidden = ("lint:", "task ", "scripts/", "check_")
    for guide in guides:
        if LintGuideAudience.AGENT not in guide.audiences:
            continue
        if any(term in guide.summary for term in forbidden):
            issues.append(f"LINTGUIDE007: {guide.id} agent summary must read as an AGENTS.md rule")
    return issues


def _validate_agents_md_sync(root: Path, collection: LintGuideCollection) -> list[str]:
    agents_md_path = root / AGENTS_MD_PATH
    if not agents_md_path.exists():
        return [f"LINTGUIDE008: missing {AGENTS_MD_PATH}"]
    match = AGENTS_MD_SECTION_PATTERN.search(agents_md_path.read_text(encoding="utf-8"))
    if match is None:
        return [f"LINTGUIDE008: {AGENTS_MD_PATH} is missing the '{AGENTS_MD_SECTION_NAME}' section"]
    actual = "\n".join(AGENTS_MD_BULLET_PATTERN.findall(match.group(1))) + "\n"
    expected = render_agent(select_guides(collection, variant="agent"))
    if actual != expected:
        return [f"LINTGUIDE008: {AGENTS_MD_PATH} '{AGENTS_MD_SECTION_NAME}' is stale; run tool:guide:lint:agent"]
    return []


def _validate_guide_locations(root: Path, sidecar_paths: tuple[Path, ...] | None = None) -> list[str]:
    paths = sidecar_paths if sidecar_paths is not None else iter_sidecar_paths(root)
    issues: list[str] = []
    for path in paths:
        relative = path.relative_to(root) if path.is_absolute() else path
        expected_parent = GUIDE_ROOT / _category_dir_name(root, path)
        if relative.parent != expected_parent:
            issues.append(f"LINTGUIDE009: {relative} must be under {expected_parent}/")
    return issues


def _category_dir_name(root: Path, path: Path) -> str:
    absolute = path if path.is_absolute() else root / path
    guides = load_sidecar(absolute)
    categories = {guide.category.value for guide in guides}
    if len(categories) != 1:
        return "<multiple-categories>"
    return next(iter(categories))


def run_check(
    root: Path,
    artifact_path: Path = ARTIFACT_PATH,
    schema_path: Path = SCHEMA_PATH,
) -> list[str]:
    issues = check_artifacts(artifact_path, schema_path, root)
    try:
        collection = build_collection(root)
    except (OSError, ValueError, TypeError) as error:
        return issues + [f"LINTGUIDE001: {error}"]
    task_names = _task_names(root)
    for guide in collection.guides:
        issues.extend(_validate_docs(root, guide))
        issues.extend(_validate_tasks(guide, task_names))
        issues.extend(_validate_category_link(guide))
    issues.extend(_validate_sources(root, collection.guides))
    issues.extend(_validate_agent_variant(collection.guides))
    issues.extend(_validate_agent_summaries(collection.guides))
    issues.extend(_validate_agents_md_sync(root, collection))
    issues.extend(_validate_guide_locations(root))
    return issues


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate lint guide metadata.")
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--artifact-path", type=Path, default=ARTIFACT_PATH)
    parser.add_argument("--schema-path", type=Path, default=SCHEMA_PATH)
    args = parser.parse_args()
    issues = run_check(args.root.resolve(), args.artifact_path, args.schema_path)
    if issues:
        for issue in issues:
            rich_console.print_error(issue)
        return 1
    rich_console.print_success("Lint guide metadata OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
