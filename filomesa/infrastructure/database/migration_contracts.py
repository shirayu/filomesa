"""Closed operator request and result contracts for database migrations."""

from pydantic import BaseModel, ConfigDict

from filomesa.infrastructure.database.migrations import MigrationRevision


class MigrationPlanResult(BaseModel):
    """Read-only database revision plan."""

    model_config = ConfigDict(frozen=True)

    current_revision: MigrationRevision
    target_head: MigrationRevision
    pending_revisions: tuple[MigrationRevision, ...]

    @property
    def is_current(self) -> bool:
        """Whether the database is already at head."""
        return not self.pending_revisions


class MigrationApplyRequest(BaseModel):
    """Explicit writer-quiescence confirmation for migration mutation."""

    model_config = ConfigDict(frozen=True)

    confirm_quiesced: bool = False


class MigrationApplyResult(BaseModel):
    """Committed migration application receipt."""

    model_config = ConfigDict(frozen=True)

    previous_revision: MigrationRevision
    applied_revisions: tuple[MigrationRevision, ...]
    current_revision: MigrationRevision


class ArtifactRepairRequest(BaseModel):
    """Explicit writer-quiescence confirmation for current artifact repair."""

    model_config = ConfigDict(frozen=True)

    confirm_quiesced: bool = False


class ArtifactRepairResult(BaseModel):
    """Committed current-artifact repair receipt."""

    model_config = ConfigDict(frozen=True)

    current_revision: MigrationRevision
    verified: bool = True
