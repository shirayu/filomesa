"""Tests for lint guide metadata contracts."""

from pathlib import Path
from textwrap import dedent

import pytest
from pydantic import ValidationError

from scripts.lint.py.repo import check_lint_guides
from scripts.packages.lint_guides.collect import (
    check_artifacts,
    iter_sidecar_paths,
    load_sidecar,
    render_artifact,
    render_schema,
)
from scripts.packages.lint_guides.models import LintGuide, LintGuideCollection
from scripts.packages.lint_guides.render import render_agent, render_full_toml, select_guides


def _guide(**overrides: object) -> LintGuide:
    data: dict[str, object] = {
        "id": "contracts.sample",
        "source": Path("scripts/check_sample.py"),
        "task": "lint:contracts:sample",
        "category": "contracts",
        "priority": "high",
        "audiences": ("agent", "human"),
        "title": "Sample guide",
        "summary": "Keep generated contracts aligned.",
        "docs": (Path("docs/cross-cutting/tasks.md"),),
        "checks": (),
        "tags": ("contracts",),
    }
    data.update(overrides)
    return LintGuide.model_validate(data)


def _write_sidecar(path: Path, *, source: str = "scripts/check_sample.py", guide_id: str = "contracts.sample") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        dedent(
            f"""
            [[guides]]
            id = "{guide_id}"
            source = "{source}"
            task = "lint:contracts:sample"
            category = "contracts"
            priority = "high"
            audiences = ["agent", "human"]
            title = "Sample guide"
            summary = "Keep generated contracts aligned."
            docs = ["docs/cross-cutting/tasks.md"]
            checks = []
            tags = ["contracts"]
            """
        ),
        encoding="utf-8",
    )


@pytest.mark.parametrize(
    ("field", "value", "message"),
    [
        ("source", Path("/scripts/check_sample.py"), "source path must be relative"),
        ("source", Path("../scripts/check_sample.py"), "source path must not escape"),
        ("source", Path("tools/check_sample.py"), "source path must be under scripts/"),
        ("docs", (Path("/docs/tasks.md"),), "doc path must be relative"),
        ("docs", (Path("../docs/tasks.md"),), "doc path must not escape"),
        ("docs", (Path("README.md"),), "doc path must be under docs/"),
    ],
)
def test_lint_guide_rejects_unsafe_paths(field: str, value: object, message: str) -> None:
    with pytest.raises(ValidationError, match=message):
        _guide(**{field: value})


@pytest.mark.parametrize(
    ("field", "value", "message"),
    [
        ("audiences", ("agent", "agent"), "audiences must be unique"),
        ("checks", ("lint:contracts:a", "lint:contracts:a"), "checks must be unique"),
        ("tags", ("contract", "contract"), "tags must be unique"),
    ],
)
def test_lint_guide_rejects_duplicate_sequence_values(field: str, value: object, message: str) -> None:
    with pytest.raises(ValidationError, match=message):
        _guide(**{field: value})


def test_lint_guide_collection_rejects_duplicate_ids_and_tasks() -> None:
    with pytest.raises(ValidationError, match="guide ids must be unique"):
        LintGuideCollection(guides=(_guide(), _guide(task="lint:contracts:other")))

    with pytest.raises(ValidationError, match="guide tasks must be unique"):
        LintGuideCollection(guides=(_guide(), _guide(id="contracts.other")))


def test_load_sidecar_requires_guides_table(tmp_path: Path) -> None:
    sidecar = tmp_path / "scripts" / "check_sample.lint-guide.toml"
    sidecar.parent.mkdir(parents=True)
    sidecar.write_text("schema_version = 1\n", encoding="utf-8")

    with pytest.raises(ValueError, match="must contain \\[\\[guides\\]\\] entries"):
        load_sidecar(sidecar)


def test_load_sidecar_allows_aggregated_guide_to_reference_remote_source(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    sidecar = Path("scripts/lint/guides/check_sample.lint-guide.toml")
    _write_sidecar(sidecar, source="scripts/lint/py/contracts/check_sample.py")

    guides = load_sidecar(sidecar)

    assert guides[0].source == Path("scripts/lint/py/contracts/check_sample.py")


def test_iter_sidecar_paths_finds_script_and_package_sidecars(tmp_path: Path) -> None:
    script_sidecar = tmp_path / "scripts" / "check_sample.lint-guide.toml"
    package_sidecar = tmp_path / "scripts" / "lint_guides" / "lint-guide.toml"
    script_sidecar.parent.mkdir(parents=True)
    package_sidecar.parent.mkdir(parents=True)
    script_sidecar.write_text("", encoding="utf-8")
    package_sidecar.write_text("", encoding="utf-8")

    assert iter_sidecar_paths(tmp_path) == (script_sidecar, package_sidecar)


def test_run_check_requires_guides_to_be_aggregated_under_lint_guides(tmp_path: Path) -> None:
    sidecar = tmp_path / "scripts" / "check_sample.lint-guide.toml"
    _write_sidecar(sidecar)

    issues = check_lint_guides._validate_guide_locations(tmp_path, (sidecar,))

    assert issues == [
        "LINTGUIDE009: scripts/check_sample.lint-guide.toml must be under scripts/lint/guides/contracts/",
    ]


def test_run_check_requires_guides_to_be_under_their_category_directory(tmp_path: Path) -> None:
    sidecar = tmp_path / "scripts" / "lint" / "guides" / "check_sample.lint-guide.toml"
    _write_sidecar(sidecar)

    issues = check_lint_guides._validate_guide_locations(tmp_path, (sidecar,))

    assert issues == [
        "LINTGUIDE009: scripts/lint/guides/check_sample.lint-guide.toml must be under scripts/lint/guides/contracts/",
    ]


def test_run_check_accepts_final_aggregated_guide_layout(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    (tmp_path / "AGENTS.md").write_text(
        "# Development Instructions\n\n## Key Lint Rules\n\n- Keep generated contracts aligned.\n",
        encoding="utf-8",
    )
    (tmp_path / "docs" / "cross-cutting").mkdir(parents=True)
    (tmp_path / "docs" / "cross-cutting" / "tasks.md").write_text("# Tasks\n", encoding="utf-8")
    (tmp_path / "taskfiles").mkdir()
    (tmp_path / "taskfiles" / "Taskfile.vars.yml").write_text(
        dedent(
            """
            vars:
              FILE_SCRIPT_CHECK_SAMPLE: scripts/lint/py/contracts/check_sample.py
            """
        ),
        encoding="utf-8",
    )
    (tmp_path / "taskfiles" / "Taskfile.lint.yml").write_text(
        dedent(
            """
            tasks:
              contracts:sample:
                cmds:
                  - python scripts/lint/py/contracts/check_sample.py
            """
        ),
        encoding="utf-8",
    )
    (tmp_path / "taskfiles" / "Taskfile.build.yml").write_text("tasks: {}\n", encoding="utf-8")
    (tmp_path / "taskfiles" / "Taskfile.tool.yml").write_text("tasks: {}\n", encoding="utf-8")
    (tmp_path / "scripts" / "lint" / "py" / "contracts").mkdir(parents=True)
    (tmp_path / "scripts" / "lint" / "py" / "contracts" / "check_sample.py").write_text("", encoding="utf-8")
    _write_sidecar(
        tmp_path / "scripts" / "lint" / "guides" / "contracts" / "check_sample.lint-guide.toml",
        source="scripts/lint/py/contracts/check_sample.py",
    )
    collection = LintGuideCollection(
        guides=load_sidecar(tmp_path / "scripts/lint/guides/contracts/check_sample.lint-guide.toml")
    )
    artifact = tmp_path / "config" / "lint" / "guides.gen.json"
    schema = tmp_path / "config" / "schema" / "lint-guide.schema.gen.json"
    artifact.parent.mkdir(parents=True)
    schema.parent.mkdir(parents=True)
    artifact.write_text(render_artifact(collection), encoding="utf-8")
    schema.write_text(render_schema(), encoding="utf-8")

    issues = check_lint_guides.run_check(tmp_path, artifact_path=artifact, schema_path=schema)

    assert issues == []


def test_lint_guide_schema_allows_canonical_categories() -> None:
    schema = render_schema()

    assert '"deadcode"' in schema


def test_render_artifact_returns_stable_json() -> None:
    collection = LintGuideCollection(guides=(_guide(),))

    assert render_artifact(collection) == dedent(
        """\
        {
          "generated_by": "scripts/packages/lint_guides/collect.py",
          "guides": [
            {
              "audiences": [
                "agent",
                "human"
              ],
              "category": "contracts",
              "checks": [],
              "docs": [
                "docs/cross-cutting/tasks.md"
              ],
              "id": "contracts.sample",
              "priority": "high",
              "source": "scripts/check_sample.py",
              "summary": "Keep generated contracts aligned.",
              "tags": [
                "contracts"
              ],
              "task": "lint:contracts:sample",
              "title": "Sample guide"
            }
          ],
          "schema_version": 1
        }
        """
    )


def test_check_artifacts_reports_missing_and_stale_artifacts(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    _write_sidecar(Path("scripts/check_sample.lint-guide.toml"))
    artifact = Path("config/lint/guides.gen.json")
    schema = Path("config/schema/lint-guide.schema.gen.json")

    assert check_artifacts(artifact, schema, Path(".")) == [
        "LINTGUIDE001: missing artifact config/lint/guides.gen.json",
        "LINTGUIDE001: missing artifact config/schema/lint-guide.schema.gen.json",
    ]

    artifact.parent.mkdir(parents=True)
    schema.parent.mkdir(parents=True)
    artifact.write_text('{"stale": true}\n', encoding="utf-8")
    schema.write_text('{"stale": true}\n', encoding="utf-8")

    assert check_artifacts(artifact, schema, Path(".")) == [
        "LINTGUIDE001: stale artifact config/lint/guides.gen.json",
        "LINTGUIDE001: stale artifact config/schema/lint-guide.schema.gen.json",
    ]


def test_select_guides_filters_agent_category_priority_and_rejects_unknown_variant() -> None:
    critical_agent = _guide(id="contracts.critical", priority="critical")
    high_agent = _guide(id="contracts.high", source=Path("scripts/check_high.py"), task="lint:contracts:high")
    medium_agent = _guide(
        id="contracts.medium",
        source=Path("scripts/check_medium.py"),
        task="lint:contracts:medium",
        priority="medium",
    )
    human_only = _guide(
        id="style.human",
        source=Path("scripts/check_style.py"),
        task="lint:style:human",
        category="style",
        audiences=("human",),
    )
    collection = LintGuideCollection(guides=(medium_agent, human_only, high_agent, critical_agent))

    selected = select_guides(collection, variant="agent")
    assert [guide.id for guide in selected] == ["contracts.critical", "contracts.high"]
    assert select_guides(collection, variant="full", category="style") == [human_only]
    assert select_guides(collection, variant="full", priority="medium") == [medium_agent]

    with pytest.raises(ValueError, match="unsupported variant"):
        select_guides(collection, variant="compact")


def test_render_agent_and_full_toml_outputs() -> None:
    guide = _guide()
    collection = LintGuideCollection(guides=(guide,))

    assert render_agent([guide]) == "- Keep generated contracts aligned.\n"
    assert render_full_toml(collection, [guide]) == dedent(
        """\
        schema_version = 1
        registered_scripts = ["scripts/check_sample.py"]
        registered_tasks = ["lint:contracts:sample"]

        [[guides]]
        id = "contracts.sample"
        source = "scripts/check_sample.py"
        task = "lint:contracts:sample"
        category = "contracts"
        priority = "high"
        audiences = ["agent", "human"]
        title = "Sample guide"
        summary = "Keep generated contracts aligned."
        docs = ["docs/cross-cutting/tasks.md"]
        checks = []
        tags = ["contracts"]
        """
    )


def test_run_check_reports_broken_contracts(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    (tmp_path / "taskfiles").mkdir()
    (tmp_path / "taskfiles" / "Taskfile.build.yml").write_text("tasks: {}\n", encoding="utf-8")
    (tmp_path / "taskfiles" / "Taskfile.tool.yml").write_text("tasks: {}\n", encoding="utf-8")
    (tmp_path / "taskfiles" / "Taskfile.lint.yml").write_text(
        dedent(
            """
            tasks:
              contracts:sample:
                cmds:
                  - python scripts/check_missing.py
            """
        ),
        encoding="utf-8",
    )
    (tmp_path / "taskfiles" / "Taskfile.vars.yml").write_text("vars: {}\n", encoding="utf-8")
    (tmp_path / "scripts").mkdir()
    (tmp_path / "scripts" / "check_missing.lint-guide.toml").write_text(
        dedent(
            """
            [[guides]]
            id = "style.sample"
            source = "scripts/check_missing.py"
            task = "lint:contracts:missing"
            category = "style"
            priority = "high"
            audiences = ["agent"]
            title = "Broken guide"
            summary = "Run task lint for scripts/check_missing.py."
            docs = ["docs/missing.md"]
            checks = []
            tags = []
            """
        ),
        encoding="utf-8",
    )

    issues = check_lint_guides.run_check(
        tmp_path,
        artifact_path=Path("config/lint/guides.gen.json"),
        schema_path=Path("config/schema/lint-guide.schema.gen.json"),
    )

    assert "LINTGUIDE002: style.sample references missing doc docs/missing.md" in issues
    assert "LINTGUIDE003: style.sample references missing task lint:contracts:missing" in issues
    assert "LINTGUIDE004: style.sample category does not match task/check namespaces" in issues
    assert "LINTGUIDE006: style.sample references missing source scripts/check_missing.py" in issues
    assert "LINTGUIDE007: style.sample agent summary must read as an AGENTS.md rule" in issues
    assert "LINTGUIDE008: AGENTS.md is missing the 'Key Lint Rules' section" not in issues
    assert any(issue.startswith("LINTGUIDE008: missing AGENTS.md") for issue in issues)


@pytest.mark.parametrize(
    ("section", "expect_issue"),
    [
        ("## Key Lint Rules\n\n- Keep generated contracts aligned.\n", False),
        ("## Key Lint Rules\n\n- Stale bullet text.\n", True),
        ("## Other Section\n\n- Not the guide section.\n", True),
    ],
)
def test_validate_agents_md_sync_detects_drift(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, section: str, expect_issue: bool
) -> None:
    monkeypatch.chdir(tmp_path)
    content = f"# Development Instructions\n\n{section}\n## Mandatory Rules\n"
    (tmp_path / "AGENTS.md").write_text(content, encoding="utf-8")
    collection = LintGuideCollection(guides=(_guide(),))

    issues = check_lint_guides._validate_agents_md_sync(tmp_path, collection)

    assert bool(issues) is expect_issue
