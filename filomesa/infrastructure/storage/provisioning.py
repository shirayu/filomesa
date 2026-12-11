"""Provision an S3-compatible bucket and its media lifecycle policy."""

from __future__ import annotations

import time
from collections.abc import Callable, Mapping
from enum import StrEnum
from typing import Any, Protocol

from botocore.exceptions import BotoCoreError, ClientError
from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, ValidationError
from pydantic_settings import BaseSettings, SettingsConfigDict

from filomesa.domain.errors.codes import MediaErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.identifiers import DurationSeconds
from filomesa.infrastructure.config.environment_storage import EnvironmentStorageSettings
from filomesa.infrastructure.config.storage_defaults import STORAGE_PROVISION_RETRY_INTERVAL_SECONDS

_MAX_ATTEMPTS_ENV = "SEAWEEDFS_S3_INIT_MAX_ATTEMPTS"
_RETRY_INTERVAL_ENV = "SEAWEEDFS_S3_INIT_RETRY_INTERVAL_SECONDS"
_TRANSIENT_ERROR_CODES = {
    "InternalError",
    "RequestTimeout",
    "ServiceUnavailable",
    "SlowDown",
    "Timeout",
}
_PENDING_TAG_KEY = "filomesa-media-lifecycle"
_PENDING_TAG_VALUE = "pending"
_RESPONSE_ADAPTER: TypeAdapter[dict[str, Any]] = TypeAdapter(dict[str, Any])


class LifecycleRuleId(StrEnum):
    """Closed lifecycle rule identifiers owned by the media contract."""

    EXPIRE_PENDING_MEDIA_AFTER_ONE_DAY = "ExpirePendingMediaAfterOneDay"


_LIFECYCLE_RULE_ID = LifecycleRuleId.EXPIRE_PENDING_MEDIA_AFTER_ONE_DAY


class StorageProvisioningSettings(EnvironmentStorageSettings, BaseSettings):
    """Storage settings read without requiring unrelated application settings."""

    model_config = SettingsConfigDict(
        env_prefix="FILOMESA_STORAGE__",
        extra="ignore",
        hide_input_in_errors=True,
    )


class StorageProvisioningRetrySettings(BaseSettings):
    """Retry settings for the bundled SeaweedFS startup race."""

    max_attempts: int = Field(default=30, ge=1, validation_alias=_MAX_ATTEMPTS_ENV)
    retry_interval_seconds: DurationSeconds = Field(
        default=STORAGE_PROVISION_RETRY_INTERVAL_SECONDS, validation_alias=_RETRY_INTERVAL_ENV
    )

    model_config = SettingsConfigDict(extra="ignore", hide_input_in_errors=True)


class LifecycleTag(BaseModel):
    """S3 lifecycle tag filter."""

    model_config = ConfigDict(populate_by_name=True, extra="ignore")

    key: str = Field(alias="Key")
    value: str = Field(alias="Value")


class LifecycleFilter(BaseModel):
    """S3 lifecycle filter."""

    model_config = ConfigDict(populate_by_name=True, extra="ignore")

    tag: LifecycleTag = Field(alias="Tag")


class LifecycleExpiration(BaseModel):
    """S3 lifecycle expiration configuration."""

    model_config = ConfigDict(populate_by_name=True, extra="ignore")

    days: int = Field(alias="Days")


class LifecycleRule(BaseModel):
    """Subset of an S3 lifecycle rule used by this contract."""

    model_config = ConfigDict(populate_by_name=True, extra="ignore")

    rule_id: LifecycleRuleId = Field(alias="ID")
    status: str = Field(alias="Status")
    filter_: LifecycleFilter | None = Field(default=None, alias="Filter")
    expiration: LifecycleExpiration | None = Field(default=None, alias="Expiration")


class LifecycleConfiguration(BaseModel):
    """S3 lifecycle configuration request/response contract."""

    model_config = ConfigDict(populate_by_name=True, extra="ignore")

    rules: list[LifecycleRule] = Field(alias="Rules")


class S3Client(Protocol):
    """S3 operations required by bucket provisioning."""

    def head_bucket(self, **_: Any) -> Mapping[str, Any]: ...  # pragma: no cover

    def create_bucket(self, **_: Any) -> Mapping[str, Any]: ...  # pragma: no cover

    def put_bucket_lifecycle_configuration(self, **_: Any) -> Mapping[str, Any]: ...  # pragma: no cover

    def get_bucket_lifecycle_configuration(self, **_: Any) -> Mapping[str, Any]: ...  # pragma: no cover


def create_s3_client(settings: StorageProvisioningSettings) -> S3Client:
    """Create an S3 client using the application storage credential contract."""
    import boto3

    client_kwargs: dict[str, Any] = {}
    if settings.endpoint_url:
        client_kwargs["endpoint_url"] = settings.endpoint_url
    if settings.access_key_id:
        client_kwargs["aws_access_key_id"] = settings.access_key_id.get_secret_value()
    if settings.secret_access_key:
        client_kwargs["aws_secret_access_key"] = settings.secret_access_key.get_secret_value()
    if settings.region != "auto":
        client_kwargs["region_name"] = settings.region
    boto3_api: Any = boto3
    boto3_client: Any = boto3_api.client("s3", **client_kwargs)
    return boto3_client


def provision_storage(
    client: S3Client,
    *,
    bucket: str,
    max_attempts: int,
    retry_interval_seconds: DurationSeconds,
    sleep: Callable[[int], None] = time.sleep,
) -> None:
    """Create or wait for a bucket, then apply and verify its lifecycle policy."""
    _ensure_bucket_ready(
        client,
        bucket=bucket,
        max_attempts=max_attempts,
        retry_interval_seconds=retry_interval_seconds,
        sleep=sleep,
    )
    desired = _desired_lifecycle_configuration()
    try:
        client.put_bucket_lifecycle_configuration(
            Bucket=bucket,
            LifecycleConfiguration=desired.model_dump(by_alias=True, exclude_none=True),
        )
        client.head_bucket(Bucket=bucket)
        actual = LifecycleConfiguration.model_validate(client.get_bucket_lifecycle_configuration(Bucket=bucket))
    except (BotoCoreError, ClientError) as error:
        raise _storage_error(f"Could not configure bucket lifecycle: {_describe_error(error)}") from error
    except ValidationError as error:
        raise _storage_error(f"Could not verify bucket lifecycle: {error}") from error

    if not _contains_pending_media_rule(actual):
        raise _storage_error(f"Bucket {bucket} lifecycle verification failed: {_LIFECYCLE_RULE_ID} was not found.")


def _ensure_bucket_ready(
    client: S3Client,
    *,
    bucket: str,
    max_attempts: int,
    retry_interval_seconds: DurationSeconds,
    sleep: Callable[[int], None],
) -> None:
    last_error: BotoCoreError | ClientError | None = None
    for attempt in range(1, max_attempts + 1):
        error = _head_bucket_error(client, bucket)
        if error is None:
            return
        if _is_missing_bucket(error):
            create_error = _create_bucket_error(client, bucket)
            if create_error is None:
                return
            error = create_error
        if not _is_transient_error(error):
            raise _storage_error(f"Bucket readiness check failed: {_describe_error(error)}") from error
        last_error = error

        if attempt == max_attempts:
            break
        sleep(retry_interval_seconds)

    message = f"Bucket {bucket} was not ready after {max_attempts} attempts"
    if last_error is not None:
        message = f"{message}: {_describe_error(last_error)}"
    raise _storage_error(message) from last_error


def _head_bucket_error(client: S3Client, bucket: str) -> BotoCoreError | ClientError | None:
    try:
        client.head_bucket(Bucket=bucket)
    except (BotoCoreError, ClientError) as error:
        return error
    return None


def _create_bucket_error(client: S3Client, bucket: str) -> BotoCoreError | ClientError | None:
    try:
        client.create_bucket(Bucket=bucket)
    except (BotoCoreError, ClientError) as error:
        if _is_bucket_already_owned(error):
            return None
        return error
    return None


def _desired_lifecycle_configuration() -> LifecycleConfiguration:
    return LifecycleConfiguration.model_validate(
        {
            "Rules": [
                {
                    "ID": _LIFECYCLE_RULE_ID,
                    "Status": "Enabled",
                    "Filter": {"Tag": {"Key": _PENDING_TAG_KEY, "Value": _PENDING_TAG_VALUE}},
                    "Expiration": {"Days": 1},
                }
            ]
        }
    )


def _contains_pending_media_rule(configuration: LifecycleConfiguration) -> bool:
    return any(
        rule.rule_id == _LIFECYCLE_RULE_ID
        and rule.status == "Enabled"
        and rule.filter_ is not None
        and rule.filter_.tag.key == _PENDING_TAG_KEY
        and rule.filter_.tag.value == _PENDING_TAG_VALUE
        and rule.expiration is not None
        and rule.expiration.days == 1
        for rule in configuration.rules
    )


def _is_missing_bucket(error: BotoCoreError | ClientError) -> bool:
    code, status = _error_code_and_status(error)
    return code in {"404", "NoSuchBucket", "NotFound"} or status == 404


def _is_bucket_already_owned(error: BotoCoreError | ClientError) -> bool:
    code, _ = _error_code_and_status(error)
    return code == "BucketAlreadyOwnedByYou"


def _is_transient_error(error: BotoCoreError | ClientError) -> bool:
    if isinstance(error, BotoCoreError) and not isinstance(error, ClientError):
        return True
    code, status = _error_code_and_status(error)
    return code in _TRANSIENT_ERROR_CODES or status in {408, 429} or status >= 500


def _error_code_and_status(error: BotoCoreError | ClientError) -> tuple[str, int]:
    if not isinstance(error, ClientError):
        return "", 0
    raw_response: object = error.response  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType]  # botocore response is untyped.
    response = _RESPONSE_ADAPTER.validate_python(raw_response)
    error_payload = _RESPONSE_ADAPTER.validate_python(response.get("Error", {}))
    code = str(error_payload.get("Code", ""))
    metadata = _RESPONSE_ADAPTER.validate_python(response.get("ResponseMetadata", {}))
    status_value = metadata.get("HTTPStatusCode", 0)
    return code, int(status_value) if isinstance(status_value, int) else 0


def _describe_error(error: BotoCoreError | ClientError) -> str:
    if isinstance(error, ClientError):
        code, _ = _error_code_and_status(error)
        raw_response: object = error.response  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType]  # botocore response is untyped.
        response = _RESPONSE_ADAPTER.validate_python(raw_response)
        error_payload = _RESPONSE_ADAPTER.validate_python(response.get("Error", {}))
        message = error_payload.get("Message")
        return f"{code}: {message}" if message else code
    return str(error)


def _storage_error(message: str) -> AppException:
    return AppException(MediaErrorCode.STORAGE_ERROR, message=message)


__all__ = [
    "LifecycleConfiguration",
    "S3Client",
    "StorageProvisioningRetrySettings",
    "StorageProvisioningSettings",
    "create_s3_client",
    "provision_storage",
]
