"""CI keeps E2E phase results and failure diagnostics available."""

from pathlib import Path
from typing import Any

import yaml

from tests.factories import validate_json_object

TASKFILE = Path("taskfiles/Taskfile.test.yml")
CI_WORKFLOW = Path(".github/workflows/ci.yml")


def test_ci_e2e_runs_history_phase_after_normal_and_model_selection() -> None:
    taskfile: Any = yaml.safe_load(TASKFILE.read_text(encoding="utf-8"))
    tasks = validate_json_object(taskfile["tasks"])
    ci_steps = tasks["e2e:ci"]["cmds"]
    phase_names = [command["task"].removeprefix("e2e:") for command in ci_steps]

    assert phase_names == ["_core", "_controlled-model-selection", "_controlled-chat-history"]
    history_phase = tasks["e2e:_controlled-chat-history"]
    history_vars = history_phase["cmds"][0]["vars"]
    assert history_vars["XDIST_ARGS"] == "-n 2 --dist=loadfile"
    assert history_vars["JUNIT_PATH"].endswith("controlled-chat-history-junit.xml")
    assert history_vars["OPERATIONS_PATH"].endswith("controlled-chat-history-operations.json")


def test_ci_uploads_e2e_outputs_and_text_diagnostics_even_after_failure() -> None:
    workflow: Any = yaml.safe_load(CI_WORKFLOW.read_text(encoding="utf-8"))
    jobs = validate_json_object(workflow["jobs"])
    steps = jobs["build-and-test-e2e"]["steps"]
    run_index = next(index for index, step in enumerate(steps) if step.get("name") == "Run E2E tests")
    upload = steps[run_index + 1]

    assert upload["name"] == "Upload E2E diagnostics"
    assert upload["if"] == "always()"
    assert upload["uses"].startswith("actions/upload-artifact@")
    assert upload["with"]["retention-days"] == 1
    assert upload["with"]["if-no-files-found"] == "warn"
    paths = str(upload["with"]["path"])
    assert "coverage/e2e/*.xml" in paths
    assert "coverage/e2e/*-operations.json" in paths
    assert "artifacts/e2e/failures/**/*.txt" in paths
