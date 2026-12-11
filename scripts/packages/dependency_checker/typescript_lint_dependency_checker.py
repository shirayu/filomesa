"""Check Taskfile reachability for duplicate grouped TypeScript lint checks."""

from collections.abc import Callable, Mapping
from typing import Any, cast


class TypeScriptLintDependencyChecker:
    """Find direct Taskfile calls that duplicate checks in reachable TS groups."""

    def __init__(
        self,
        *,
        tasks: dict[str, Any],
        taskfile_prefixes: Mapping[str, str],
        resolve_string: Callable[[str], str],
        command_values: Callable[[object], list[str]],
        find_script_paths: Callable[[str], list[str]],
    ) -> None:
        self.tasks = tasks
        self.taskfile_prefixes = taskfile_prefixes
        self.resolve_string = resolve_string
        self.command_values = command_values
        self.find_script_paths = find_script_paths

    def find_duplicate_uses(self, raw_manifest: object, root_task: str) -> list[str]:
        if not isinstance(raw_manifest, dict) or root_task not in self.tasks:
            return []
        manifest = cast(dict[str, Any], raw_manifest)
        reachable_tasks = self._reachable_tasks(root_task)
        grouped_checks = self._reachable_grouped_checks(manifest, reachable_tasks)
        direct_uses = self._direct_grouped_script_uses(reachable_tasks, grouped_checks)
        return [
            f"{root_task} reaches TypeScript lint script {script} outside its grouped runner "
            f"through task(s): {', '.join(sorted(task_names))}"
            for script, task_names in sorted(direct_uses.items())
        ]

    def _reachable_tasks(self, root_task: str) -> set[str]:
        reachable: set[str] = set()
        pending = [root_task]
        while pending:
            task_name = pending.pop()
            if task_name not in reachable and task_name in self.tasks:
                reachable.add(task_name)
                pending.extend(self._task_references(task_name))
        return reachable

    def _task_references(self, task_name: str) -> list[str]:
        task = self.tasks.get(task_name)
        if not isinstance(task, dict):
            return []
        task_body = cast(dict[str, Any], task)
        references = self._dependency_references(task_name, task_body.get("deps"))
        references.extend(self._command_task_references(task_name, task_body.get("cmds")))
        return references

    def _dependency_references(self, task_name: str, dependencies: object) -> list[str]:
        if not isinstance(dependencies, list):
            return []
        return [
            resolved
            for dependency in cast(list[Any], dependencies)
            if isinstance(dependency, str)
            if (resolved := self._resolve_reference(task_name, dependency)) is not None
        ]

    def _command_task_references(self, task_name: str, commands: object) -> list[str]:
        if not isinstance(commands, list):
            return []
        references: list[str] = []
        for command in cast(list[Any], commands):
            if not isinstance(command, dict):
                continue
            child_task = cast(dict[str, Any], command).get("task")
            if isinstance(child_task, str):
                resolved = self._resolve_reference(task_name, child_task)
                if resolved is not None:
                    references.append(resolved)
        return references

    def _resolve_reference(self, current_task: str, reference: str) -> str | None:
        if reference in self.tasks:
            return reference
        prefix = self.taskfile_prefixes.get(current_task, "")
        prefixed_reference = f"{prefix}{reference}"
        return prefixed_reference if prefixed_reference in self.tasks else None

    def _reachable_grouped_checks(
        self,
        manifest: dict[str, Any],
        reachable_tasks: set[str],
    ) -> dict[str, set[str]]:
        checks_by_script: dict[str, set[str]] = {}
        for group_name, group in manifest.items():
            if self._group_runner_is_reachable(group_name, group, reachable_tasks):
                self._add_group_checks(group, checks_by_script)
        return checks_by_script

    def _group_runner_is_reachable(
        self,
        group_name: object,
        raw_group: object,
        reachable_tasks: set[str],
    ) -> bool:
        if not isinstance(group_name, str) or not isinstance(raw_group, dict):
            return False
        group = cast(dict[str, Any], raw_group)
        aggregate_task = group.get("aggregateTask")
        if not isinstance(aggregate_task, str):
            return False
        return any(self._is_runner_task(task_name, aggregate_task, group_name) for task_name in reachable_tasks)

    def _is_runner_task(self, task_name: str, aggregate_task: str, group_name: str) -> bool:
        if self._local_task_name(task_name) != aggregate_task:
            return False
        task = self.tasks.get(task_name)
        if not isinstance(task, dict):
            return False
        task_body = cast(dict[str, Any], task)
        return any(
            self._runs_grouped_runner(command, group_name) for command in self.command_values(task_body.get("cmds"))
        )

    def _runs_grouped_runner(self, command: str, group_name: str) -> bool:
        rendered = self.resolve_string(command)
        marker = "run-ts-lints.ts "
        if marker not in rendered:
            return False
        runner_arguments = rendered.split(marker, maxsplit=1)[1].split()
        return bool(runner_arguments) and runner_arguments[0] == group_name

    def _add_group_checks(self, raw_group: object, checks_by_script: dict[str, set[str]]) -> None:
        if not isinstance(raw_group, dict):
            return
        checks = cast(dict[str, Any], raw_group).get("checks")
        if not isinstance(checks, list):
            return
        for raw_check in cast(list[Any], checks):
            if not isinstance(raw_check, dict):
                continue
            check = cast(dict[str, Any], raw_check)
            script = check.get("script")
            task = check.get("task")
            if isinstance(script, str) and isinstance(task, str):
                checks_by_script.setdefault(script, set()).add(task)

    def _direct_grouped_script_uses(
        self,
        reachable_tasks: set[str],
        grouped_checks: dict[str, set[str]],
    ) -> dict[str, set[str]]:
        direct_uses: dict[str, set[str]] = {}
        for task_name in reachable_tasks:
            task = self.tasks.get(task_name)
            if not isinstance(task, dict):
                continue
            commands = self.command_values(cast(dict[str, Any], task).get("cmds"))
            for command in commands:
                for script in self.find_script_paths(self.resolve_string(command)):
                    check_tasks = grouped_checks.get(script, set())
                    if self._task_matches_group_check(task_name, check_tasks):
                        direct_uses.setdefault(script, set()).add(task_name)
        return direct_uses

    def _task_matches_group_check(self, task_name: str, check_tasks: set[str]) -> bool:
        local_task_name = self._local_task_name(task_name)
        return any(
            local_task_name == check_task or local_task_name.startswith(f"{check_task}:") for check_task in check_tasks
        )

    def _local_task_name(self, task_name: str) -> str:
        task_prefix = self.taskfile_prefixes.get(task_name, "")
        if task_prefix:
            return task_name.removeprefix(task_prefix)
        return task_name.removeprefix("lint:") if task_name.startswith("lint:") else task_name
