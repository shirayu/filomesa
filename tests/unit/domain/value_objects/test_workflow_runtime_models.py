"""Workflow runtime value-object contract tests."""

from typing import Any

import pytest
from pydantic import ValidationError

from filomesa.domain.value_objects.workflow_runtime_models import StepOutput


@pytest.mark.parametrize(
    "result",
    [
        None,
        True,
        17,
        2.5,
        "completed",
        {"ok": True, "items": [None, 3, {"name": "step"}]},
        ["value", 4, {"enabled": False}],
    ],
)
def test_step_output_accepts_json_values(result: Any) -> None:
    """The public step result accepts the JSON scalar, object, and array values."""
    output = StepOutput.model_validate({"patch": {}, "result": result, "control": "continue"})

    assert output.result == result


def test_step_output_rejects_non_json_python_objects() -> None:
    """Python objects outside the JSON value vocabulary fail model validation."""

    class NonJsonResult:
        pass

    with pytest.raises(ValidationError) as exc_info:
        StepOutput.model_validate({"patch": {}, "result": NonJsonResult(), "control": "continue"})

    assert all(error["loc"][0] == "result" for error in exc_info.value.errors())
