"""Tests for infrastructure/database/models.py helpers."""

from datetime import UTC, datetime

from sqlmodel import SQLModel

from filomesa.infrastructure.database.models import (
    ApiKey,
    User,
    _ensure_utc_timezone,
)


def test_ensure_utc_timezone_converts_naive_datetime() -> None:
    """Naive datetime fields should be converted to UTC-aware values."""
    naive_created_at = datetime(2025, 1, 1, 12, 0, 0)
    user = User(
        username="tester",
        email="tester@example.com",
        created_at=naive_created_at,
    )

    _ensure_utc_timezone(user, None)

    assert user.created_at.tzinfo == UTC


def test_ensure_utc_timezone_keeps_aware_datetime() -> None:
    """Already-aware datetime fields should remain unchanged."""
    aware_created_at = datetime(2025, 1, 1, 12, 0, 0, tzinfo=UTC)
    user = User(
        username="tester",
        email="tester@example.com",
        created_at=aware_created_at,
    )

    _ensure_utc_timezone(user, None)

    assert user.created_at == aware_created_at
    assert user.created_at.tzinfo == UTC


def test_ensure_utc_timezone_ignores_none_datetime_fields() -> None:
    """Optional DateTime fields with None should not raise or be modified."""
    creator = User(username="creator", email="c@example.com")
    assert creator.id is not None
    api_key = ApiKey(created_by=creator.id, name="key", key_hash="hash")
    assert api_key.last_used_at is None
    _ensure_utc_timezone(api_key, None)
    assert api_key.last_used_at is None


def test_user_authentication_secrets_have_separate_schema_owners() -> None:
    tables = SQLModel.metadata.tables
    user_table = tables["users"]
    assert "hashed_password" not in user_table.columns

    local_table = tables["local_credentials"]
    local_columns = local_table.columns
    assert local_columns["user_id"].primary_key is True
    assert local_columns["password_hash"].nullable is False
    assert local_columns["password_changed_at"].nullable is True
    local_fk = next(iter(local_columns["user_id"].foreign_keys))
    assert local_fk.target_fullname == "users.id"
    assert local_fk.ondelete == "CASCADE"

    federated_table = tables["federated_identities"]
    federated_columns = federated_table.columns
    assert federated_columns["issuer"].nullable is False
    assert federated_columns["subject"].nullable is False
    assert federated_columns["last_authenticated_at"].nullable is True
    federated_fk = next(iter(federated_columns["user_id"].foreign_keys))
    assert federated_fk.ondelete == "CASCADE"
    indexes = federated_table.indexes
    unique_identity_index = next(index for index in indexes if index.name == "uq_federated_identities_issuer_subject")
    assert [column.name for column in unique_identity_index.columns] == ["issuer", "subject"]
    assert unique_identity_index.unique is True
