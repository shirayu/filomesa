import json
import os
from enum import StrEnum
from pathlib import Path
from typing import Any, Protocol, cast

from pydantic import BaseModel, ConfigDict, HttpUrl, TypeAdapter, ValidationError, model_validator

from filomesa.domain.errors.codes import ValidationErrorCode
from filomesa.domain.errors.exceptions import AppException


class CLIAuthKind(StrEnum):
    """Supported persisted CLI authentication kinds."""

    API_KEY = "api_key"


_AUTH_PAYLOAD_ADAPTER: TypeAdapter[dict[str, object]] = TypeAdapter(dict[str, object])


class CLIAuthState(BaseModel):
    """Persisted CLI server target and authentication state."""

    model_config = ConfigDict(frozen=True)

    version: int = 1
    server_url: HttpUrl | None = None
    credential_type: CLIAuthKind | None = None
    api_key: str | None = None

    @model_validator(mode="before")
    @classmethod
    def normalize_payload(cls, data: Any) -> Any:
        """Normalize persisted auth payloads before validation."""
        if not isinstance(data, dict):
            return data
        raw_data = _AUTH_PAYLOAD_ADAPTER.validate_python(data)
        if raw_data.get("access_token"):
            raise AppException(
                ValidationErrorCode.FIELD_INVALID,
                message=(
                    "Saved CLI access_token credentials are no longer supported. "
                    "Re-run `filomesa auth login` and provide an API key through the environment or hidden prompt."
                ),
            )
        normalized: dict[str, object] = dict(raw_data)
        if normalized.get("credential_type") is None and normalized.get("api_key"):
            normalized["credential_type"] = CLIAuthKind.API_KEY
        return normalized

    @property
    def auth_value(self) -> str | None:
        """Return the active persisted credential value."""
        if self.credential_type == CLIAuthKind.API_KEY:
            return self.api_key
        return None

    @classmethod
    def from_payload(cls, payload: dict[str, object]) -> CLIAuthState:
        """Validate and normalize persisted auth payloads."""
        if payload.get("access_token"):
            raise AppException(
                ValidationErrorCode.FIELD_INVALID,
                message=(
                    "Saved CLI access_token credentials are no longer supported. "
                    "Re-run `filomesa auth login` and provide an API key through the environment or hidden prompt."
                ),
            )
        state = cls.model_validate(payload)
        validate_auth_state_consistency(state)
        return state


def validate_auth_state_consistency(state: CLIAuthState) -> None:
    """Validate mutually exclusive credential fields."""
    if state.credential_type == CLIAuthKind.API_KEY and state.api_key is None:
        raise AppException(
            ValidationErrorCode.FIELD_INVALID,
            message="credential_type api_key requires api_key",
        )

    if state.api_key is not None and state.credential_type is None:
        raise AppException(
            ValidationErrorCode.FIELD_INVALID,
            message="saved credential requires credential_type",
        )


class CLIAuthStoreInterface(Protocol):
    """Interface for persisted CLI auth storage."""

    def load(self) -> CLIAuthState | None: ...  # pragma: no cover

    def save(self, state: CLIAuthState) -> None: ...  # pragma: no cover

    def clear(self) -> None: ...  # pragma: no cover

    @property
    def auth_path(self) -> Path: ...  # pragma: no cover


class FileCLIAuthStore:
    """File-backed CLI auth storage."""

    def __init__(self, auth_path: Path | None = None) -> None:
        self._auth_path = auth_path or self.default_auth_path()

    @property
    def auth_path(self) -> Path:
        return self._auth_path

    def load(self) -> CLIAuthState | None:
        if not self.auth_path.exists():
            return None

        try:
            payload = json.loads(self.auth_path.read_text(encoding="utf-8"))
            if not isinstance(payload, dict):
                raise AppException(
                    ValidationErrorCode.FIELD_INVALID,
                    message=f"Invalid CLI auth state at {self.auth_path}",
                )
            return CLIAuthState.from_payload(cast(dict[str, object], payload))
        except (json.JSONDecodeError, ValidationError, AppException) as exc:
            raise AppException(
                ValidationErrorCode.FIELD_INVALID,
                message=f"Invalid CLI auth state at {self.auth_path}",
            ) from exc

    def save(self, state: CLIAuthState) -> None:
        self.auth_path.parent.mkdir(parents=True, exist_ok=True)
        payload = state.model_dump_json(indent=2).encode("utf-8")
        fd = os.open(
            self.auth_path,
            os.O_WRONLY | os.O_CREAT | os.O_TRUNC,
            0o600,
        )
        try:
            with os.fdopen(fd, "wb") as file_obj:
                file_obj.write(payload)
            os.chmod(self.auth_path, 0o600)
        except Exception:
            try:
                os.close(fd)
            except OSError:
                pass
            raise

    def clear(self) -> None:
        if self.auth_path.exists():
            self.auth_path.unlink()

    @staticmethod
    def default_auth_path() -> Path:
        config_root = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))
        return config_root / "filomesa" / "cli_auth.json"
