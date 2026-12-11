"""Frontend workflow usecase error code contract."""

from __future__ import annotations

from enum import StrEnum


class WorkflowUseCaseErrorCode(StrEnum):
    """Error codes for workflow CRUD/import-export usecases in frontend."""

    INVALID = "workflow.invalid"
    DUPLICATE_ID = "workflow.duplicate_id"
    NOT_FOUND = "workflow.not_found"
    INVALID_USER_ID = "workflow.invalid_user_id"
    STORAGE_CORRUPTED = "workflow.storage_corrupted"
