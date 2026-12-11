"""CI cache dependency checker."""

from pathlib import Path
from typing import Any, cast

from .checker_base import DependencyCheckerBase

ALLOWED_ACCELERATOR_CACHE_PATHS = (
    Path("~/.cache/uv"),
    Path("~/.local/share/pnpm/store"),
    Path("~/.cache/ms-playwright"),
    Path(".pytest_cache"),
    Path("node_modules/.vite"),
    Path("node_modules/.vitest"),
)
CACHE_HIT_CONDITIONAL_JOBS = frozenset({"setup"})


class CIChecker(DependencyCheckerBase):
    """Check CI cache configurations for missing files."""

    def __init__(
        self,
        project_root: Path,
    ) -> None:
        """Initialize checker."""
        super().__init__(project_root)
        self.ci_path = project_root / ".github/workflows/ci.yml"

    def check(self) -> None:
        """Check CI cache configurations for missing files."""
        ci_data = self.load_yaml(self.ci_path)
        ci: dict[str, Any] = ci_data if ci_data is not None else {}
        jobs_raw = ci.get("jobs", {})
        if not isinstance(jobs_raw, dict):
            return
        jobs: dict[str, Any] = cast(dict[str, Any], jobs_raw)

        self._check_cache_paths(jobs)
        self._check_cache_hit_condition_ownership(jobs)
        self._check_workflow_script_references(ci)

    def _check_cache_paths(self, jobs: dict[str, Any]) -> None:
        """Allow only caches whose contents cannot replace correctness work.

        Args:
            jobs: CI job definitions
        """
        for step_name, with_data in self._cache_steps(jobs):
            raw_path = with_data.get("path", "")
            for path in self._cache_paths(raw_path):
                if not self._is_allowed_accelerator_cache_path(path):
                    self.violations.append(f"CI cache '{step_name}' path '{path}' is not an approved accelerator cache")

    def _check_cache_hit_condition_ownership(self, jobs: dict[str, Any]) -> None:
        """Keep cache-hit setup shortcuts out of correctness jobs."""
        for job_name, job in jobs.items():
            if not isinstance(job, dict) or job_name in CACHE_HIT_CONDITIONAL_JOBS:
                continue
            raw_steps = cast(dict[str, Any], job).get("steps", [])
            if not isinstance(raw_steps, list):
                continue
            for raw_step in cast(list[Any], raw_steps):
                if not isinstance(raw_step, dict):
                    continue
                step = cast(dict[str, Any], raw_step)
                condition = step.get("if", "")
                if not isinstance(condition, str) or "cache-hit" not in condition:
                    continue
                raw_name = step.get("name", "<unnamed>")
                step_name = raw_name if isinstance(raw_name, str) else "<unnamed>"
                self.violations.append(f"CI step '{step_name}' uses a cache-hit condition outside the setup job")

    def _cache_steps(self, jobs: dict[str, Any]) -> list[tuple[str, dict[str, Any]]]:
        cache_steps: list[tuple[str, dict[str, Any]]] = []
        for step_name, step in self._named_steps(jobs):
            if step.get("uses", "").startswith("actions/cache@"):
                with_data = step.get("with", {})
                if isinstance(with_data, dict):
                    cache_steps.append((step_name, cast(dict[str, Any], with_data)))
        return cache_steps

    def _named_steps(self, jobs: dict[str, Any]) -> list[tuple[str, dict[str, Any]]]:
        steps: list[tuple[str, dict[str, Any]]] = []
        for job in jobs.values():
            if not isinstance(job, dict):
                continue
            raw_steps = cast(dict[str, Any], job).get("steps", [])
            if not isinstance(raw_steps, list):
                continue
            for raw_step in cast(list[Any], raw_steps):
                if not isinstance(raw_step, dict):
                    continue
                step = cast(dict[str, Any], raw_step)
                raw_name = step.get("name", "<unnamed>")
                step_name = raw_name if isinstance(raw_name, str) else "<unnamed>"
                steps.append((step_name, step))
        return steps

    @staticmethod
    def _cache_paths(raw_path: object) -> list[str]:
        if isinstance(raw_path, str):
            return [line.strip() for line in raw_path.splitlines() if line.strip()]
        if isinstance(raw_path, list):
            return [str(path).strip() for path in cast(list[Any], raw_path) if str(path).strip()]
        return []

    @staticmethod
    def _is_allowed_accelerator_cache_path(path: str) -> bool:
        normalized = Path(path.removeprefix("./").rstrip("/"))
        return any(
            normalized == allowed or normalized.is_relative_to(allowed) for allowed in ALLOWED_ACCELERATOR_CACHE_PATHS
        )

    def _check_workflow_script_references(self, ci: dict[str, Any]) -> None:
        for value in self._string_values(ci):
            for match in self.SCRIPT_PATH_PATTERN.finditer(value):
                script_path = self._repo_relative(match.group(0))
                if script_path.startswith("scripts/packages/"):
                    self.violations.append(
                        f"CI workflow must not reference {script_path} directly; use a public entrypoint "
                        "under scripts/lint/, scripts/generate/, scripts/audit/, or scripts/tools/"
                    )
                    continue
                if not script_path.startswith(self.SCRIPT_ENTRYPOINT_DIRS):
                    self.violations.append(
                        "CI workflow script path must use a public entrypoint under scripts/lint/, "
                        f"scripts/generate/, scripts/audit/, or scripts/tools/: {script_path}"
                    )
                    continue
                if not (self.project_root / script_path).exists():
                    self.violations.append(f"CI workflow references missing script {script_path}")

    def _string_values(self, value: object) -> list[str]:
        if isinstance(value, str):
            return [value]
        if isinstance(value, list):
            values: list[str] = []
            for item in cast(list[Any], value):
                values.extend(self._string_values(item))
            return values
        if isinstance(value, dict):
            values = []
            for item in cast(dict[str, Any], value).values():
                values.extend(self._string_values(item))
            return values
        return []

    @staticmethod
    def _repo_relative(value: str) -> str:
        normalized = value.replace("\\", "/")
        for prefix in ("./", "/"):
            while normalized.startswith(prefix):
                normalized = normalized.removeprefix(prefix)
        return normalized
