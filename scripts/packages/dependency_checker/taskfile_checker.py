"""Taskfile.yml dependency checker."""

import json
import re
from pathlib import Path
from typing import Any, cast

from .checker_base import DependencyCheckerBase
from .typescript_lint_dependency_checker import TypeScriptLintDependencyChecker


class TaskfileChecker(DependencyCheckerBase):
    """Check Taskfile.yml for missing dependencies."""

    FINGERPRINTED_COMPOSITE_TASK_EXEMPTIONS = frozenset({"build:frontend"})

    REQUIRED_LEAF_SOURCES = {
        "build:setup:generate:api": (
            "scripts/generate/openapi/fix_openapi_schema.py",
            "scripts/generate/api_contracts/**/*.py",
        ),
        "build:setup:generate:routes": ("scripts/generate/routes/generate-routes.js",),
    }

    # regex: justified - extracts a TypeScript runner script path from a JSON manifest key like "scripts/x.ts":
    RUNNER_SCRIPT_PATTERN = re.compile(r'"(scripts/[A-Za-z0-9_./-]+\.ts)"\s*:')
    TS_LINT_MANIFEST_PATHS = (Path("config/lint/ts-groups.json"),)
    LINT_ALL_TASK = "lint:all"

    def __init__(
        self,
        project_root: Path,
        broad_patterns: list[str] | None = None,
    ) -> None:
        """Initialize checker."""
        super().__init__(project_root, broad_patterns)
        self.taskfile_path = project_root / "Taskfile.yml"
        self.taskfile_prefixes: dict[str, str] = {}

    def check(self) -> None:
        """Check Taskfile.yml for missing dependencies."""
        taskfile_data = self.load_yaml(self.taskfile_path)
        taskfile: dict[str, Any] = taskfile_data if taskfile_data is not None else {}
        self.task_vars = {**self._load_taskfile_vars(), **self.extract_task_vars(taskfile)}
        self.resolved_vars = self.resolve_task_vars(self.task_vars)
        tasks = self._load_task_map(taskfile, self.taskfile_path)

        self._check_build_task(tasks)
        self._check_fingerprint_boundaries(tasks)
        self._check_lint_tasks(tasks)
        self._check_broad_patterns(tasks)
        self._check_script_structure(tasks)
        self._check_ts_lint_registry()
        self._check_ts_lint_aggregate_dependencies(tasks)

    def _check_build_task(self, tasks: dict[str, Any]) -> None:
        """Check build task for missing dependencies.

        Args:
            tasks: Task definitions
        """
        for task_name, required_files in self.REQUIRED_LEAF_SOURCES.items():
            if task_name not in tasks:
                continue

            task = tasks[task_name]
            sources = self.resolve_source_list(task.get("sources", []))

            for required_file in required_files:
                if not self._source_contains(sources, required_file):
                    self.violations.append(f"Task '{task_name}' missing script '{required_file}' in sources")

    def _check_fingerprint_boundaries(self, tasks: dict[str, Any]) -> None:
        """Ensure structured child-task commands are not hidden by a parent fingerprint."""
        for task_name, task in tasks.items():
            if not isinstance(task, dict):
                continue
            task_body = cast(dict[str, Any], task)
            if task_name in self.FINGERPRINTED_COMPOSITE_TASK_EXEMPTIONS:
                continue
            if not self._has_structured_child_task_command(task_body.get("cmds")):
                continue
            if task_body.get("sources") or task_body.get("generates"):
                self.violations.append(
                    f"Task '{task_name}' must not declare sources/generates around structured child-task commands"
                )

    @staticmethod
    def _has_structured_child_task_command(commands: object) -> bool:
        if not isinstance(commands, list):
            return False
        return any(
            isinstance(command, dict) and isinstance(cast(dict[str, Any], command).get("task"), str)
            for command in cast(list[Any], commands)
        )

    def _check_lint_tasks(self, tasks: dict[str, Any]) -> None:
        """Check lint tasks for missing dependencies.

        Args:
            tasks: Task definitions
        """
        pass

    def _check_script_structure(self, tasks: dict[str, Any]) -> None:
        self._check_script_root_files()
        self._check_file_script_vars()
        self._check_task_script_references(tasks)

    def _load_task_map(
        self,
        taskfile: dict[str, Any],
        taskfile_path: Path,
        prefix: str = "",
        seen: set[Path] | None = None,
    ) -> dict[str, Any]:
        seen_paths: set[Path] = seen if seen is not None else set()
        resolved_path = taskfile_path.resolve()
        if resolved_path in seen_paths:
            return {}
        seen_paths.add(resolved_path)

        tasks: dict[str, Any] = {}
        tasks_raw = taskfile.get("tasks", {})
        if isinstance(tasks_raw, dict):
            for task_name, task in cast(dict[str, Any], tasks_raw).items():
                qualified_task_name = f"{prefix}{task_name}"
                tasks[qualified_task_name] = task
                self.taskfile_prefixes[qualified_task_name] = prefix

        includes_raw = taskfile.get("includes", {})
        if not isinstance(includes_raw, dict):
            return tasks
        for alias, include_spec in cast(dict[str, Any], includes_raw).items():
            include_path = self._include_path(taskfile_path, include_spec)
            if include_path is None or not include_path.exists():
                continue
            include_data = self.load_yaml(include_path)
            if not isinstance(include_data, dict):
                continue
            flattened = isinstance(include_spec, dict) and cast(dict[str, Any], include_spec).get("flatten") is True
            child_prefix = prefix if flattened else f"{prefix}{alias}:"
            tasks.update(self._load_task_map(include_data, include_path, child_prefix, seen_paths))
        return tasks

    def _include_path(self, taskfile_path: Path, include_spec: object) -> Path | None:
        raw_path: str | None
        if isinstance(include_spec, str):
            raw_path = include_spec
        elif isinstance(include_spec, dict):
            raw_taskfile = cast(dict[str, Any], include_spec).get("taskfile")
            raw_path = raw_taskfile if isinstance(raw_taskfile, str) else None
        else:
            raw_path = None
        if raw_path is None:
            return None
        rendered = self.resolve_string(raw_path)
        path = Path(rendered)
        if not path.is_absolute():
            path = taskfile_path.parent / path
        return path

    def _check_script_root_files(self) -> None:
        scripts_dir = self.project_root / "scripts"
        if not scripts_dir.exists():
            return
        for path in sorted(scripts_dir.iterdir()):
            if not path.is_file() or path.suffix not in self.SCRIPT_IMPLEMENTATION_SUFFIXES:
                continue
            relative = path.relative_to(self.project_root).as_posix()
            self.violations.append(
                "scripts root implementation file must move under lint/, generate/, audit/, tools/, or packages/: "
                f"{relative}"
            )

    def _check_file_script_vars(self) -> None:
        variables = self._load_taskfile_vars()
        resolved = self.resolve_task_vars(variables)
        for name, raw_value in sorted(variables.items()):
            if not name.startswith("FILE_SCRIPT_"):
                continue
            rendered = self._repo_relative(resolved.get(name, raw_value))
            if rendered.startswith("scripts/packages/"):
                self.violations.append(
                    f"Taskfile variable {name} must not expose scripts/packages/ as a task entrypoint"
                )
                continue
            if not rendered.startswith("scripts/"):
                continue
            if not rendered.startswith(self.SCRIPT_ENTRYPOINT_DIRS):
                self.violations.append(
                    f"Taskfile variable {name} must point to a public entrypoint under scripts/lint/, "
                    f"scripts/generate/, scripts/audit/, or scripts/tools/: {rendered}"
                )
            if not (self.project_root / rendered).exists():
                self.violations.append(f"Taskfile variable {name} points to missing script {rendered}")

    def _check_task_script_references(self, tasks: dict[str, Any]) -> None:
        variables = self._load_taskfile_vars()
        self.resolved_vars = self.resolve_task_vars({**self.task_vars, **variables})
        for task_name, task in tasks.items():
            if not isinstance(task, dict):
                continue
            task_body = cast(dict[str, Any], task)
            self._check_task_script_values(task_name, "command", self._command_values(task_body.get("cmds")))
            self._check_task_script_values(task_name, "source", self.resolve_source_list(task_body.get("sources")))
            self._check_task_script_values(task_name, "generate", self.resolve_source_list(task_body.get("generates")))

    def _check_task_script_values(self, task_name: str, field_name: str, values: list[str]) -> None:
        for value in values:
            rendered = self.resolve_string(value)
            for match in self.SCRIPT_PATH_PATTERN.finditer(rendered):
                script_path = self._repo_relative(match.group(0))
                if script_path.startswith("scripts/packages/"):
                    if field_name == "source":
                        continue
                    if field_name == "command":
                        self.violations.append(
                            f"Task '{task_name}' must not call {script_path} directly; use a public entrypoint "
                            "under scripts/lint/, scripts/generate/, scripts/audit/, or scripts/tools/"
                        )
                    else:
                        self.violations.append(
                            f"Task '{task_name}' {field_name} must not reference {script_path} directly; use a public "
                            "entrypoint under scripts/lint/, scripts/generate/, scripts/audit/, or scripts/tools/"
                        )
                elif not script_path.startswith(self.SCRIPT_ENTRYPOINT_DIRS):
                    if field_name == "command":
                        self.violations.append(
                            f"Task '{task_name}' must call scripts through a public entrypoint under scripts/lint/, "
                            f"scripts/generate/, scripts/audit/, or scripts/tools/: {script_path}"
                        )
                    else:
                        self.violations.append(
                            f"Task '{task_name}' {field_name} must use a public entrypoint under scripts/lint/, "
                            f"scripts/generate/, scripts/audit/, or scripts/tools/: {script_path}"
                        )

    @staticmethod
    def _command_values(commands: object) -> list[str]:
        if not isinstance(commands, list):
            return []
        values: list[str] = []
        for command in cast(list[Any], commands):
            if isinstance(command, str):
                values.append(command)
            elif isinstance(command, dict):
                command_text = cast(dict[str, Any], command).get("cmd", "")
                if isinstance(command_text, str):
                    values.append(command_text)
        return values

    def _check_ts_lint_registry(self) -> None:
        manifest_path = self._ts_lint_manifest_path()
        runner_path = self.project_root / "scripts" / "lint" / "ts" / "repo" / "run-ts-lints.ts"
        if manifest_path is None or not runner_path.exists():
            return
        try:
            raw_manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as error:
            self.violations.append(
                f"{manifest_path.relative_to(self.project_root).as_posix()} is invalid JSON: {error.msg}"
            )
            return
        manifest_relative = manifest_path.relative_to(self.project_root).as_posix()
        manifest_scripts = self._ts_manifest_scripts(raw_manifest)
        runner_scripts = set(self.RUNNER_SCRIPT_PATTERN.findall(runner_path.read_text(encoding="utf-8")))
        for script in sorted(manifest_scripts - runner_scripts):
            self.violations.append(
                f"{manifest_relative} registers {script} but scripts/lint/ts/repo/run-ts-lints.ts has no runner"
            )
        for script in sorted(runner_scripts - manifest_scripts):
            self.violations.append(
                f"scripts/lint/ts/repo/run-ts-lints.ts registers {script} but {manifest_relative} does not include it"
            )

    def _check_ts_lint_aggregate_dependencies(self, tasks: dict[str, Any]) -> None:
        manifest_path = self._ts_lint_manifest_path()
        if manifest_path is None or self.LINT_ALL_TASK not in tasks:
            return
        try:
            raw_manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            return
        checker = TypeScriptLintDependencyChecker(
            tasks=tasks,
            taskfile_prefixes=self.taskfile_prefixes,
            resolve_string=self.resolve_string,
            command_values=self._command_values,
            find_script_paths=self.SCRIPT_PATH_PATTERN.findall,
        )
        self.violations.extend(checker.find_duplicate_uses(raw_manifest, self.LINT_ALL_TASK))

    def _ts_lint_manifest_path(self) -> Path | None:
        for relative_path in self.TS_LINT_MANIFEST_PATHS:
            path = self.project_root / relative_path
            if path.exists():
                return path
        return None

    def _load_taskfile_vars(self) -> dict[str, str]:
        vars_path = self.project_root / "taskfiles" / "Taskfile.vars.yml"
        if not vars_path.exists():
            return {}
        data = self.load_yaml(vars_path)
        if not isinstance(data, dict):
            return {}
        return self.extract_task_vars(data)

    @staticmethod
    def _ts_manifest_scripts(raw_manifest: object) -> set[str]:
        return set(TaskfileChecker._ts_manifest_tasks_by_script(raw_manifest))

    @staticmethod
    def _ts_manifest_tasks_by_script(raw_manifest: object) -> dict[str, set[str]]:
        if not isinstance(raw_manifest, dict):
            return {}
        manifest = cast(dict[str, Any], raw_manifest)
        tasks_by_script: dict[str, set[str]] = {}
        for raw_group in manifest.values():
            if not isinstance(raw_group, dict):
                continue
            group = cast(dict[str, Any], raw_group)
            checks = group.get("checks")
            if not isinstance(checks, list):
                continue
            for raw_check in cast(list[Any], checks):
                if not isinstance(raw_check, dict):
                    continue
                check = cast(dict[str, Any], raw_check)
                script = check.get("script")
                task = check.get("task")
                if isinstance(script, str) and isinstance(task, str):
                    tasks_by_script.setdefault(script, set()).add(task)
        return tasks_by_script

    @staticmethod
    def _repo_relative(value: str) -> str:
        normalized = value.replace("\\", "/")
        for prefix in ("{{.ROOT_DIR}}/", "./", "/"):
            while normalized.startswith(prefix):
                normalized = normalized.removeprefix(prefix)
        return normalized

    def _check_broad_patterns(self, tasks: dict[str, Any]) -> None:
        """Check for overly broad patterns in sources.

        Args:
            tasks: Task definitions
        """
        for task_name, task in tasks.items():
            sources = self.resolve_source_list(task.get("sources", []))

            for source in sources:
                if source in self.broad_patterns:
                    self.warnings.append(
                        f"Task '{task_name}' uses broad pattern '{source}' - consider more specific patterns"
                    )

    @classmethod
    def _source_contains(cls, sources: list[str], required_file: str) -> bool:
        return any(cls._repo_relative(source) == required_file for source in sources)
