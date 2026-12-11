"""JSON path key constants for JSONB column access.

These constants are the sole authoritative source for string keys used in
SQLAlchemy JSONB path queries (e.g. column["key"].as_string()).
If GenerationRequestSnapshot or GenerationResult field names change, update
here; the regression tests in test_json_keys.py will catch the mismatch.
"""

GENERATION_REQUEST_MODEL_KEY = "model"
GENERATION_RESULT_TOKEN_USAGE_KEY = "token_usage"
GENERATION_RESULT_TOTAL_TOKENS_KEY = "total_tokens"
