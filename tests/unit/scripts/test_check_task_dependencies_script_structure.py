"""Tests for check_task_dependencies script - scripts/config cleanup structure contracts."""

from pathlib import Path
from textwrap import dedent

from scripts.packages.dependency_checker.taskfile_checker import TaskfileChecker


def _write_json(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(dedent(content), encoding="utf-8")


class TestScriptStructureChecks:
    """Tests for scripts/config cleanup structure contracts."""

    def test_lint_all_rejects_grouped_typescript_check_through_another_task(
        self,
        tmp_project: Path,
    ) -> None:
        script = "scripts/lint/ts/repo/check-sample.ts"
        (tmp_project / "Taskfile.yml").write_text(
            dedent(
                f"""
                version: '3'
                tasks:
                  lint:all:
                    deps: [lint:repo:ts-custom, lint:repo:manual]
                  lint:repo:ts-custom:
                    cmds: [pnpm exec tsx scripts/lint/ts/repo/run-ts-lints.ts repo]
                  lint:repo:manual:
                    cmds: [pnpm exec tsx {script}]
                """
            ),
            encoding="utf-8",
        )
        _write_json(
            tmp_project / "config" / "lint" / "ts-groups.json",
            f'{{"repo": {{"aggregateTask": "repo:ts-custom", "checks": '
            f'[{{"task": "repo:manual", "script": "{script}"}}]}}}}',
        )
        runner_path = tmp_project / "scripts" / "lint" / "ts" / "repo" / "run-ts-lints.ts"
        runner_path.parent.mkdir(parents=True)
        runner_path.write_text(f'const runnerByScript = {{ "{script}": runSample }};\n', encoding="utf-8")

        checker = TaskfileChecker(tmp_project)
        checker.check()

        assert (
            f"lint:all reaches TypeScript lint script {script} outside its grouped runner "
            "through task(s): lint:repo:manual" in checker.violations
        )

    def test_lint_all_accepts_grouped_typescript_check_without_direct_task_path(
        self,
        tmp_project: Path,
    ) -> None:
        script = "scripts/lint/ts/repo/check-sample.ts"
        (tmp_project / "Taskfile.yml").write_text(
            dedent(
                """
                version: '3'
                tasks:
                  lint:all:
                    cmds:
                      - task: lint:repo:ts-custom
                  lint:repo:ts-custom:
                    cmds: [pnpm exec tsx scripts/lint/ts/repo/run-ts-lints.ts repo]
                """
            ),
            encoding="utf-8",
        )
        _write_json(
            tmp_project / "config" / "lint" / "ts-groups.json",
            f'{{"repo": {{"aggregateTask": "repo:ts-custom", "checks": '
            f'[{{"task": "repo:sample", "script": "{script}"}}]}}}}',
        )
        runner_path = tmp_project / "scripts" / "lint" / "ts" / "repo" / "run-ts-lints.ts"
        runner_path.parent.mkdir(parents=True)
        runner_path.write_text(f'const runnerByScript = {{ "{script}": runSample }};\n', encoding="utf-8")

        checker = TaskfileChecker(tmp_project)
        checker.check()

        assert not any("lint:all reaches TypeScript lint script" in issue for issue in checker.violations)

    def test_lint_all_resolves_dependencies_through_prefixed_taskfile_includes(
        self,
        tmp_project: Path,
    ) -> None:
        script = "scripts/lint/ts/contracts/check-sample.ts"
        (tmp_project / "Taskfile.yml").write_text(
            dedent(
                """
                version: '3'
                includes:
                  lint: ./taskfiles/Taskfile.lint.yml
                tasks:
                  default:
                    cmds:
                      - task: lint:all
                """
            ),
            encoding="utf-8",
        )
        (tmp_project / "taskfiles").mkdir()
        (tmp_project / "taskfiles" / "Taskfile.lint.yml").write_text(
            dedent(
                """
                version: '3'
                includes:
                  contracts:
                    taskfile: ./Taskfile.lint.contracts.yml
                    flatten: true
                tasks:
                  all:
                    deps: [contracts:ts-custom, contracts:sample]
                """
            ),
            encoding="utf-8",
        )
        (tmp_project / "taskfiles" / "Taskfile.lint.contracts.yml").write_text(
            dedent(
                f"""
                version: '3'
                tasks:
                  contracts:ts-custom:
                    cmds: [pnpm exec tsx scripts/lint/ts/repo/run-ts-lints.ts contracts]
                  contracts:sample:
                    cmds: [pnpm exec tsx {script}]
                """
            ),
            encoding="utf-8",
        )
        _write_json(
            tmp_project / "config" / "lint" / "ts-groups.json",
            f'{{"contracts": {{"aggregateTask": "contracts:ts-custom", "checks": '
            f'[{{"task": "contracts:sample", "script": "{script}"}}]}}}}',
        )
        runner_path = tmp_project / "scripts" / "lint" / "ts" / "repo" / "run-ts-lints.ts"
        runner_path.parent.mkdir(parents=True)
        runner_path.write_text(f'const runnerByScript = {{ "{script}": runSample }};\n', encoding="utf-8")

        checker = TaskfileChecker(tmp_project)
        checker.check()

        assert (
            f"lint:all reaches TypeScript lint script {script} outside its grouped runner "
            "through task(s): lint:contracts:sample" in checker.violations
        )

    def test_root_script_implementation_files_are_rejected(self, tmp_project: Path) -> None:
        (tmp_project / "Taskfile.yml").write_text("version: '3'\ntasks: {}\n")
        (tmp_project / "scripts").mkdir()
        (tmp_project / "scripts" / "check_sample.py").write_text("print('sample')\n")

        checker = TaskfileChecker(tmp_project)
        checker.check()

        expected = (
            "scripts root implementation file must move under lint/, generate/, audit/, tools/, or packages/: "
            "scripts/check_sample.py"
        )
        assert checker.violations == [
            expected,
        ]

    def test_root_shell_script_implementation_files_are_rejected(self, tmp_project: Path) -> None:
        (tmp_project / "Taskfile.yml").write_text("version: '3'\ntasks: {}\n")
        (tmp_project / "scripts").mkdir()
        (tmp_project / "scripts" / "setup_sample.sh").write_text("#!/usr/bin/env bash\n")

        checker = TaskfileChecker(tmp_project)
        checker.check()

        expected = (
            "scripts root implementation file must move under lint/, generate/, audit/, tools/, or packages/: "
            "scripts/setup_sample.sh"
        )
        assert checker.violations == [
            expected,
        ]

    def test_file_script_vars_must_exist_and_not_point_to_packages(self, tmp_project: Path) -> None:
        (tmp_project / "Taskfile.yml").write_text("version: '3'\ntasks: {}\n")
        (tmp_project / "taskfiles").mkdir()
        (tmp_project / "taskfiles" / "Taskfile.vars.yml").write_text(
            dedent(
                """
                vars:
                  ROOT_DIR: .
                  DIR_SCRIPTS: '{{.ROOT_DIR}}/scripts'
                  FILE_SCRIPT_ROOT: '{{.DIR_SCRIPTS}}/check_root.py'
                  FILE_SCRIPT_MISSING: '{{.DIR_SCRIPTS}}/lint/missing.py'
                  FILE_SCRIPT_PACKAGE: '{{.DIR_SCRIPTS}}/packages/shared.py'
                """
            ),
            encoding="utf-8",
        )
        (tmp_project / "scripts" / "packages").mkdir(parents=True)
        (tmp_project / "scripts" / "packages" / "shared.py").write_text("print('shared')\n")
        (tmp_project / "scripts" / "check_root.py").write_text("print('root')\n")

        checker = TaskfileChecker(tmp_project)
        checker.check()

        assert (
            "Taskfile variable FILE_SCRIPT_MISSING points to missing script scripts/lint/missing.py"
            in checker.violations
        )
        assert (
            "Taskfile variable FILE_SCRIPT_PACKAGE must not expose scripts/packages/ as a task entrypoint"
            in checker.violations
        )
        assert (
            "Taskfile variable FILE_SCRIPT_ROOT must point to a public entrypoint under scripts/lint/, "
            "scripts/generate/, scripts/audit/, or scripts/tools/: scripts/check_root.py" in checker.violations
        )

    def test_task_commands_must_not_call_packages_directly(self, tmp_project: Path) -> None:
        (tmp_project / "Taskfile.yml").write_text(
            dedent(
                """
                version: '3'
                tasks:
                  lint:repo:sample:
                    cmds:
                      - python scripts/packages/shared.py
                """
            )
        )

        checker = TaskfileChecker(tmp_project)
        checker.check()

        expected = (
            "Task 'lint:repo:sample' must not call scripts/packages/shared.py directly; use a public entrypoint "
            "under scripts/lint/, scripts/generate/, scripts/audit/, or scripts/tools/"
        )
        assert checker.violations == [
            expected,
        ]

    def test_task_commands_must_not_call_package_shell_scripts_directly(self, tmp_project: Path) -> None:
        (tmp_project / "Taskfile.yml").write_text(
            dedent(
                """
                version: '3'
                tasks:
                  tools:sample:
                    cmds:
                      - sh scripts/packages/tool.sh
                """
            )
        )

        checker = TaskfileChecker(tmp_project)
        checker.check()

        expected = (
            "Task 'tools:sample' must not call scripts/packages/tool.sh directly; use a public entrypoint "
            "under scripts/lint/, scripts/generate/, scripts/audit/, or scripts/tools/"
        )
        assert checker.violations == [
            expected,
        ]

    def test_task_commands_must_call_public_entrypoint_directories(self, tmp_project: Path) -> None:
        (tmp_project / "Taskfile.yml").write_text(
            dedent(
                """
                version: '3'
                tasks:
                  lint:repo:sample:
                    cmds:
                      - python scripts/check_sample.py
                """
            )
        )

        checker = TaskfileChecker(tmp_project)
        checker.check()

        expected = (
            "Task 'lint:repo:sample' must call scripts through a public entrypoint under scripts/lint/, "
            "scripts/generate/, scripts/audit/, or scripts/tools/: scripts/check_sample.py"
        )
        assert checker.violations == [
            expected,
        ]

    def test_included_task_commands_are_checked(self, tmp_project: Path) -> None:
        (tmp_project / "Taskfile.yml").write_text(
            dedent(
                """
                version: '3'
                includes:
                  lint: ./taskfiles/Taskfile.lint.yml
                tasks: {}
                """
            )
        )
        (tmp_project / "taskfiles").mkdir()
        (tmp_project / "taskfiles" / "Taskfile.lint.yml").write_text(
            dedent(
                """
                version: '3'
                tasks:
                  repo:sample:
                    cmds:
                      - python scripts/packages/shared.py
                """
            ),
            encoding="utf-8",
        )

        checker = TaskfileChecker(tmp_project)
        checker.check()

        expected = (
            "Task 'lint:repo:sample' must not call scripts/packages/shared.py directly; use a public entrypoint "
            "under scripts/lint/, scripts/generate/, scripts/audit/, or scripts/tools/"
        )
        assert expected in checker.violations

    def test_included_task_sources_and_generates_are_checked(self, tmp_project: Path) -> None:
        (tmp_project / "Taskfile.yml").write_text(
            dedent(
                """
                version: '3'
                includes:
                  build: ./taskfiles/Taskfile.build.yml
                tasks: {}
                """
            )
        )
        (tmp_project / "taskfiles").mkdir()
        (tmp_project / "taskfiles" / "Taskfile.build.yml").write_text(
            dedent(
                """
                version: '3'
                tasks:
                  sample:
                    sources:
                      - scripts/check_source.py
                      - scripts/packages/shared.py
                    generates:
                      - scripts/packages/generated.js
                    cmds:
                      - python scripts/lint/check_sample.py
                """
            ),
            encoding="utf-8",
        )

        checker = TaskfileChecker(tmp_project)
        checker.check()

        assert (
            "Task 'build:sample' source must use a public entrypoint under scripts/lint/, scripts/generate/, "
            "scripts/audit/, or scripts/tools/: scripts/check_source.py" in checker.violations
        )
        assert (
            "Task 'build:sample' generate must not reference scripts/packages/generated.js directly; use a public "
            "entrypoint under scripts/lint/, scripts/generate/, scripts/audit/, or scripts/tools/" in checker.violations
        )
        assert not any("scripts/packages/shared.py" in violation for violation in checker.violations)

    def test_final_script_structure_fixture_is_accepted(self, tmp_project: Path) -> None:
        (tmp_project / "Taskfile.yml").write_text(
            dedent(
                """
                version: '3'
                includes:
                  lint: ./taskfiles/Taskfile.lint.yml
                tasks: {}
                """
            )
        )
        (tmp_project / "taskfiles").mkdir()
        (tmp_project / "taskfiles" / "Taskfile.vars.yml").write_text(
            dedent(
                """
                vars:
                  ROOT_DIR: .
                  DIR_SCRIPTS: '{{.ROOT_DIR}}/scripts'
                  FILE_SCRIPT_CHECK_SAMPLE: '{{.DIR_SCRIPTS}}/lint/py/repo/check_sample.py'
                """
            ),
            encoding="utf-8",
        )
        (tmp_project / "taskfiles" / "Taskfile.lint.yml").write_text(
            dedent(
                """
                version: '3'
                tasks:
                  repo:sample:
                    sources:
                      - '{{.FILE_SCRIPT_CHECK_SAMPLE}}'
                    cmds:
                      - python {{.FILE_SCRIPT_CHECK_SAMPLE}}
                """
            ),
            encoding="utf-8",
        )
        (tmp_project / "scripts" / "lint" / "py" / "repo").mkdir(parents=True)
        (tmp_project / "scripts" / "lint" / "py" / "repo" / "check_sample.py").write_text("", encoding="utf-8")

        checker = TaskfileChecker(tmp_project)
        checker.check()

        assert checker.violations == []

    def test_ts_lint_group_manifest_must_match_runner_registry(self, tmp_project: Path) -> None:
        (tmp_project / "Taskfile.yml").write_text("version: '3'\ntasks: {}\n")
        _write_json(
            tmp_project / "config" / "lint" / "ts-groups.json",
            """
            {
              "repo": {
                "checks": [
                  {"task": "repo:registered", "script": "scripts/lint/ts/repo/check-registered.ts"},
                  {"task": "repo:missing", "script": "scripts/lint/ts/repo/check-missing.ts"}
                ]
              }
            }
            """,
        )
        runner_path = tmp_project / "scripts" / "lint" / "ts" / "repo" / "run-ts-lints.ts"
        runner_path.parent.mkdir(parents=True)
        runner_path.write_text(
            dedent(
                """
                const runnerByScript = {
                  "scripts/lint/ts/repo/check-registered.ts": runRegistered,
                  "scripts/lint/ts/repo/check-extra.ts": runExtra,
                };
                """
            ),
            encoding="utf-8",
        )

        checker = TaskfileChecker(tmp_project)
        checker.check()

        missing_runner = (
            "config/lint/ts-groups.json registers scripts/lint/ts/repo/check-missing.ts but "
            "scripts/lint/ts/repo/run-ts-lints.ts has no runner"
        )
        extra_runner = (
            "scripts/lint/ts/repo/run-ts-lints.ts registers scripts/lint/ts/repo/check-extra.ts but "
            "config/lint/ts-groups.json does not include it"
        )
        assert missing_runner in checker.violations
        assert extra_runner in checker.violations

    def test_ts_lint_group_manifest_uses_canonical_config_path(self, tmp_project: Path) -> None:
        (tmp_project / "Taskfile.yml").write_text("version: '3'\ntasks: {}\n")
        _write_json(
            tmp_project / "config" / "lint" / "ts-groups.json",
            """
            {
              "repo": {
                "checks": [
                  {"task": "repo:missing", "script": "scripts/lint/ts/repo/check-missing.ts"}
                ]
              }
            }
            """,
        )
        runner_path = tmp_project / "scripts" / "lint" / "ts" / "repo" / "run-ts-lints.ts"
        runner_path.parent.mkdir(parents=True)
        runner_path.write_text(
            "const runnerByScript = {\n};\n",
            encoding="utf-8",
        )

        checker = TaskfileChecker(tmp_project)
        checker.check()

        assert (
            "config/lint/ts-groups.json registers scripts/lint/ts/repo/check-missing.ts but "
            "scripts/lint/ts/repo/run-ts-lints.ts has no runner"
        ) in checker.violations
