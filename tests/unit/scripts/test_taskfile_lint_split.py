"""Taskfile checkers must keep reading every file that `Taskfile.lint.yml` flattens in.

The oracle fixture was captured from the single-file `Taskfile.lint.yml` before it was split,
so it is independent of the include-following code under test.
"""

import json
from pathlib import Path
from textwrap import dedent

from scripts.lint.py.repo import check_lint_guides
from scripts.lint.py.repo.check_task_docs import check_a, check_c, check_e
from scripts.packages.task_contracts.taskfile_includes import flattened_taskfile_paths, load_flattened_tasks
from tests.unit.scripts.conftest import WriteTaskfile

LINT_TASKFILE = Path("taskfiles/Taskfile.lint.yml")
# Tasks added after the oracle was captured; the oracle itself stays the pre-split snapshot.
ADDED_AFTER_SPLIT = frozenset(
    {
        "architecture:raw-sql",
        "architecture:domain-usecase-imports",
        "licenses",
        "style:line-count:taskfiles",
        "ux:timer-lifecycle",
        "architecture:frontend:form-reset-effect",
    }
)
ADDED_LINT_SCRIPT_SOURCES = frozenset(
    {
        "scripts/lint/py/architecture/check-raw-sql.py",
        "scripts/lint/py/architecture/check_domain_usecase_imports.py",
        "scripts/lint/ts/ux/check-timer-lifecycle.ts",
        "scripts/lint/ts/architecture/check-form-reset-effect.ts",
    }
)
ORACLE = json.loads(Path("tests/unit/scripts/data/taskfile_lint_split_oracle.json").read_text(encoding="utf-8"))


def test_flattened_lint_tasks_match_the_pre_split_task_names() -> None:
    assert set(load_flattened_tasks(LINT_TASKFILE)) == set(ORACLE["lint_task_names"]) | ADDED_AFTER_SPLIT


def test_lint_guide_checker_sees_the_pre_split_task_names() -> None:
    expected = {f"lint:{name}" for name in set(ORACLE["lint_task_names"]) | ADDED_AFTER_SPLIT}

    assert {name for name in check_lint_guides._task_names(Path.cwd()) if name.startswith("lint:")} == expected  # pyright: ignore[reportPrivateUsage]  # exercises the checker helper that owns the file set


def test_lint_guide_checker_sees_the_pre_split_script_references() -> None:
    sources = check_lint_guides._lint_script_sources(Path.cwd())  # pyright: ignore[reportPrivateUsage]  # exercises the checker helper that owns the file set

    assert sorted(str(source) for source in sources) == sorted(
        {*ORACLE["lint_script_sources"], *ADDED_LINT_SCRIPT_SOURCES}
    )


def test_split_files_are_all_flattened_into_the_lint_taskfile() -> None:
    on_disk = {path.resolve() for path in Path("taskfiles").glob("Taskfile.lint.*.yml")}
    flattened = {path.resolve() for path in flattened_taskfile_paths(LINT_TASKFILE)}

    assert on_disk
    assert on_disk <= flattened


def _write_split_lint_taskfile(write_taskfile: WriteTaskfile, root: Path, part_body: str) -> None:
    write_taskfile(
        root,
        "taskfiles/Taskfile.lint.yml",
        """
        version: '3'
        includes:
          part:
            taskfile: ./Taskfile.lint.part.yml
            flatten: true
        tasks:
          all:
            deps: [reachable]
        """,
    )
    write_taskfile(root, "taskfiles/Taskfile.lint.part.yml", part_body)
    for name in ("Taskfile.test.yml", "Taskfile.format.yml"):
        write_taskfile(root, f"taskfiles/{name}", "version: '3'\ntasks:\n  all:\n    deps: []\n")


PART_BODY = """
version: '3'
tasks:
  reachable:
    desc: reachable
    cmds:
      - echo reachable
"""


def test_check_a_reports_an_unreachable_task_in_a_split_file(write_taskfile: WriteTaskfile, tmp_path: Path) -> None:
    _write_split_lint_taskfile(write_taskfile, tmp_path, PART_BODY + "  orphan:\n    desc: orphan\n    cmds: [echo]\n")

    assert check_a(tmp_path) == [
        "taskfiles/Taskfile.lint.yml: task 'orphan' is unreachable from 'all' and has no lint:exempt annotation"
    ]


def test_check_a_honors_exempt_comment_in_a_split_file(write_taskfile: WriteTaskfile, tmp_path: Path) -> None:
    body = PART_BODY + "  # lint:exempt - manual aggregate\n  orphan:\n    desc: orphan\n    cmds: [echo]\n"
    _write_split_lint_taskfile(write_taskfile, tmp_path, body)

    assert check_a(tmp_path) == []


def test_check_c_reports_a_missing_desc_in_a_split_file(write_taskfile: WriteTaskfile, tmp_path: Path) -> None:
    _write_split_lint_taskfile(write_taskfile, tmp_path, PART_BODY + "  nodesc:\n    cmds: [echo]\n")

    assert check_c(tmp_path) == ["taskfiles/Taskfile.lint.part.yml: task 'nodesc' has cmds but no desc"]


def test_check_e_reports_underscore_names_in_a_split_file(write_taskfile: WriteTaskfile, tmp_path: Path) -> None:
    _write_split_lint_taskfile(write_taskfile, tmp_path, PART_BODY + "  bad_name:\n    desc: bad\n    cmds: [echo]\n")

    assert any("bad_name" in issue for issue in check_e(tmp_path))


def test_lint_guide_checker_reads_script_references_from_a_split_file(
    write_taskfile: WriteTaskfile, tmp_path: Path
) -> None:
    (tmp_path / "scripts").mkdir()
    (tmp_path / "scripts" / "check_part.py").write_text("", encoding="utf-8")
    write_taskfile(tmp_path, "taskfiles/Taskfile.vars.yml", "vars: {}\n")
    body = dedent(
        """
        version: '3'
        tasks:
          contracts:part:
            cmds:
              - python scripts/check_part.py
        """
    )
    _write_split_lint_taskfile(write_taskfile, tmp_path, body)

    assert check_lint_guides._lint_script_sources(tmp_path) == {Path("scripts/check_part.py")}  # pyright: ignore[reportPrivateUsage]  # exercises the checker helper that owns the file set
    assert "lint:contracts:part" in check_lint_guides._task_names(tmp_path)  # pyright: ignore[reportPrivateUsage]  # exercises the checker helper that owns the file set
