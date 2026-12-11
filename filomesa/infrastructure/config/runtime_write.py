"""Shared validation for the environment-owned runtime-write secret."""

from typing import Annotated

from pydantic import AfterValidator, Field, SecretStr, TypeAdapter

RUNTIME_WRITE_EPOCH_TOKEN_MIN_LENGTH = 43


def _require_ascii_epoch_token(token: SecretStr) -> SecretStr:
    """Reject secrets that cannot be hashed by the runtime-write contract."""
    try:
        token.get_secret_value().encode("ascii")
    except UnicodeEncodeError as error:
        raise ValueError("runtime-write epoch token must contain only ASCII characters") from error
    return token


type RuntimeWriteEpochToken = Annotated[
    SecretStr,
    Field(min_length=RUNTIME_WRITE_EPOCH_TOKEN_MIN_LENGTH),
    AfterValidator(_require_ascii_epoch_token),
]
_RUNTIME_WRITE_EPOCH_TOKEN_ADAPTER: TypeAdapter[SecretStr] = TypeAdapter(RuntimeWriteEpochToken)


def validate_runtime_write_epoch_token(token: SecretStr) -> SecretStr:
    """Return the secret after applying the shared runtime/provisioning contract."""
    return _RUNTIME_WRITE_EPOCH_TOKEN_ADAPTER.validate_python(token)
