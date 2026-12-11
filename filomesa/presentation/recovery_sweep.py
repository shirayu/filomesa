"""Mandatory startup recovery sweep composition for the application root."""

from fastapi import FastAPI

from filomesa.presentation.dependencies.infrastructure_dependencies import (
    create_recovery_runtime_write_unit_of_work_factory,
)
from filomesa.usecase.chat.durable_action_recovery_sweep import (
    RecoverySweepResult,
    run_mandatory_recovery_sweep,
)


def check_startup_recovery_wiring() -> bool:
    """Check recovery composition without creating an app or running a sweep."""
    return all(
        callable(item)
        for item in (
            create_recovery_runtime_write_unit_of_work_factory,
            run_startup_recovery_sweep,
            run_mandatory_recovery_sweep,
        )
    )


async def run_startup_recovery_sweep(app: FastAPI) -> RecoverySweepResult:
    """Run the mandatory recovery sweep using the recovery runtime-write issuer."""
    uow_factory = create_recovery_runtime_write_unit_of_work_factory(app)
    return await run_mandatory_recovery_sweep(uow_factory)
