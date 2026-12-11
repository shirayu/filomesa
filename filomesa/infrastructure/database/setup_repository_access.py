"""Unit of Work wiring for setup claim status and completion repositories.

Claim issuance is deliberately excluded from this base access mixin (see
`OperatorRepositoryAccessMixin` in `unit_of_work_capability_repositories.py`):
only the operator composition root may mint a new claim generation.
"""

from typing import Any, cast

from filomesa.infrastructure.database.unit_of_work_active_repositories import ActiveRepositories
from filomesa.infrastructure.database.unit_of_work_capability_errors import reject_uow_capability


class SetupRepositoryAccessMixin:
    """Expose setup status/completion repositories; gate claim issuance to operators."""

    @property
    def setup_claim_issuer(self) -> Any:
        return reject_uow_capability("Setup claim issuance requires the operator composition root")

    @property
    def setup_claim_status(self):
        return cast(ActiveRepositories, cast(Any, self)._repos).setup_claim_status

    @property
    def setup_completion(self):
        return cast(ActiveRepositories, cast(Any, self)._repos).setup_completion


__all__ = ["SetupRepositoryAccessMixin"]
