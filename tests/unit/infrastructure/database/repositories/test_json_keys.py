"""Regression tests for _json_keys.py constants.

These tests ensure that the string constants used in SQLAlchemy JSONB path
queries (column["key"].as_string()) match the actual field names in the
generation_request / generation_result value objects. If a field is renamed,
these tests will fail before the silent runtime breakage in list_user_sessions()
or the retired session token usage query.
"""

from filomesa.domain.value_objects.generation_record import GenerationRequestSnapshot, GenerationResult, TokenUsage
from filomesa.infrastructure.database.repositories._json_keys import (
    GENERATION_REQUEST_MODEL_KEY,
    GENERATION_RESULT_TOKEN_USAGE_KEY,
    GENERATION_RESULT_TOTAL_TOKENS_KEY,
)


def test_model_key_matches_generation_request_field() -> None:
    """GENERATION_REQUEST_MODEL_KEY must equal the GenerationRequestSnapshot.model field name."""
    assert GENERATION_REQUEST_MODEL_KEY in GenerationRequestSnapshot.model_fields


def test_token_usage_key_matches_generation_result_field() -> None:
    """GENERATION_RESULT_TOKEN_USAGE_KEY must equal the GenerationResult.token_usage field name."""
    assert GENERATION_RESULT_TOKEN_USAGE_KEY in GenerationResult.model_fields


def test_total_tokens_key_matches_token_usage_field() -> None:
    """GENERATION_RESULT_TOTAL_TOKENS_KEY must equal the TokenUsage.total_tokens field name."""
    assert GENERATION_RESULT_TOTAL_TOKENS_KEY in TokenUsage.model_fields


def test_model_key_serializes_to_expected_json_key() -> None:
    """GenerationRequestSnapshot serializes 'model' under the key used in JSONB path queries."""
    snapshot = GenerationRequestSnapshot(model="gpt-4")
    dumped = snapshot.model_dump()
    assert GENERATION_REQUEST_MODEL_KEY in dumped
    assert dumped[GENERATION_REQUEST_MODEL_KEY] == "gpt-4"


def test_total_tokens_key_serializes_to_expected_json_key() -> None:
    """TokenUsage serializes 'total_tokens' under the key used in JSONB path queries."""
    result = GenerationResult(token_usage=TokenUsage(total_tokens=42))
    dumped = result.model_dump()
    assert GENERATION_RESULT_TOKEN_USAGE_KEY in dumped
    token_usage = dumped[GENERATION_RESULT_TOKEN_USAGE_KEY]
    assert GENERATION_RESULT_TOTAL_TOKENS_KEY in token_usage
    assert token_usage[GENERATION_RESULT_TOTAL_TOKENS_KEY] == 42
