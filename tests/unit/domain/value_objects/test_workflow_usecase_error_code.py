"""Tests for frontend workflow usecase error code contract."""

from filomesa.domain.value_objects.workflow_usecase_error_code import WorkflowUseCaseErrorCode


def test_workflow_usecase_error_code_values_match_frontend_contract() -> None:
    assert {member.name: member.value for member in WorkflowUseCaseErrorCode} == {
        "INVALID": "workflow.invalid",
        "DUPLICATE_ID": "workflow.duplicate_id",
        "NOT_FOUND": "workflow.not_found",
        "INVALID_USER_ID": "workflow.invalid_user_id",
        "STORAGE_CORRUPTED": "workflow.storage_corrupted",
    }


def test_workflow_usecase_error_code_stringifies_to_contract_value() -> None:
    assert str(WorkflowUseCaseErrorCode.INVALID) == "workflow.invalid"
