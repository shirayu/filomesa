"""Tests for S3 bucket provisioning."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any
from unittest.mock import MagicMock

import pytest
from botocore.exceptions import BotoCoreError, ClientError, EndpointConnectionError
from pydantic import SecretStr

from filomesa.domain.errors.exceptions import AppException
from filomesa.infrastructure.storage import provisioning as provisioning_module
from filomesa.infrastructure.storage.provisioning import (
    StorageProvisioningSettings,
    create_s3_client,
    provision_storage,
)


class FakeS3Client:
    """Small S3 client fake with independently controlled readiness behavior."""

    def __init__(self, *, head_errors: list[ClientError] | None = None, lifecycle: Mapping[str, Any] | None = None):
        self.head_errors = list(head_errors or [])
        self.lifecycle = lifecycle
        self.created = False
        self.create_calls = 0
        self.put_calls = 0

    def head_bucket(self, **kwargs: Any) -> Mapping[str, Any]:
        self.last_bucket = str(kwargs["Bucket"])
        if self.head_errors:
            error = self.head_errors.pop(0)
            if error.response["Error"]["Code"] == "404":  # pyright: ignore[reportUnknownMemberType]  # botocore response is untyped.
                self.created = False
            raise error
        if not self.created:
            raise _s3_error("404", 404)
        return {}

    def create_bucket(self, **kwargs: Any) -> Mapping[str, Any]:
        self.last_bucket = str(kwargs["Bucket"])
        self.create_calls += 1
        self.created = True
        return {}

    def put_bucket_lifecycle_configuration(self, **kwargs: Any) -> Mapping[str, Any]:
        self.last_bucket = str(kwargs["Bucket"])
        self.put_calls += 1
        self.lifecycle = kwargs["LifecycleConfiguration"]
        return {}

    def get_bucket_lifecycle_configuration(self, **kwargs: Any) -> Mapping[str, Any]:
        self.last_bucket = str(kwargs["Bucket"])
        return self.lifecycle or {"Rules": []}


def test_provision_storage_creates_bucket_and_verifies_lifecycle() -> None:
    client = FakeS3Client()

    provision_storage(client, bucket="media", max_attempts=2, retry_interval_seconds=0)

    assert client.create_calls == 1
    assert client.put_calls == 1
    assert client.lifecycle == {
        "Rules": [
            {
                "ID": "ExpirePendingMediaAfterOneDay",
                "Status": "Enabled",
                "Filter": {"Tag": {"Key": "filomesa-media-lifecycle", "Value": "pending"}},
                "Expiration": {"Days": 1},
            }
        ]
    }


def test_provision_storage_retries_transient_readiness_error() -> None:
    client = FakeS3Client(head_errors=[_s3_error("503", 503)])
    sleeps: list[int] = []

    provision_storage(
        client,
        bucket="media",
        max_attempts=3,
        retry_interval_seconds=2,
        sleep=sleeps.append,
    )

    assert sleeps == [2]
    assert client.create_calls == 1


def test_provision_storage_does_not_create_bucket_on_auth_error() -> None:
    client = FakeS3Client(head_errors=[_s3_error("403", 403)])

    with pytest.raises(AppException, match="Bucket readiness check failed"):
        provision_storage(client, bucket="media", max_attempts=2, retry_interval_seconds=0)

    assert client.create_calls == 0


def test_provision_storage_rejects_missing_lifecycle_rule() -> None:
    client = MismatchingLifecycleClient()
    client.created = True

    with pytest.raises(AppException, match="lifecycle verification failed"):
        provision_storage(client, bucket="media", max_attempts=1, retry_interval_seconds=0)


def test_create_s3_client_uses_only_required_settings_when_optional_values_are_omitted(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    boto3 = __import__("boto3")
    client = object()
    factory = MagicMock(return_value=client)
    monkeypatch.setattr(boto3, "client", factory)
    settings = StorageProvisioningSettings(bucket="media")

    assert create_s3_client(settings) is client
    factory.assert_called_once_with("s3")


def test_create_s3_client_forwards_endpoint_credentials_and_non_auto_region(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    boto3 = __import__("boto3")
    factory = MagicMock(return_value=object())
    monkeypatch.setattr(boto3, "client", factory)
    settings = StorageProvisioningSettings(
        bucket="media",
        endpoint_url="http://seaweedfs:8333",
        access_key_id=SecretStr("access"),
        secret_access_key=SecretStr("secret"),
        region="us-east-1",
    )

    create_s3_client(settings)

    factory.assert_called_once_with(
        "s3",
        endpoint_url="http://seaweedfs:8333",
        aws_access_key_id="access",
        aws_secret_access_key="secret",
        region_name="us-east-1",
    )


def test_provision_storage_maps_client_error_during_lifecycle_configuration() -> None:
    client = LifecyclePutErrorClient(_s3_error("AccessDenied", 403))
    client.created = True

    with pytest.raises(AppException, match="Could not configure bucket lifecycle: AccessDenied: test error"):
        provision_storage(client, bucket="media", max_attempts=1, retry_interval_seconds=0)


def test_provision_storage_maps_invalid_lifecycle_response() -> None:
    client = MalformedLifecycleClient()
    client.created = True

    with pytest.raises(AppException, match="Could not verify bucket lifecycle"):
        provision_storage(client, bucket="media", max_attempts=1, retry_interval_seconds=0)


def test_ensure_bucket_ready_reports_the_last_transient_error_after_max_attempts() -> None:
    client = FakeS3Client(head_errors=[_s3_error("503", 503), _s3_error("503", 503)])

    with pytest.raises(AppException, match="was not ready after 2 attempts: 503: test error"):
        provisioning_module._ensure_bucket_ready(
            client,
            bucket="media",
            max_attempts=2,
            retry_interval_seconds=0,
            sleep=lambda _seconds: None,
        )


def test_ensure_bucket_ready_retries_after_bucket_creation_error() -> None:
    client = FailingCreateClient(_s3_error("SlowDown", 503))

    with pytest.raises(AppException, match="was not ready after 1 attempts: SlowDown: test error"):
        provisioning_module._ensure_bucket_ready(
            client,
            bucket="media",
            max_attempts=1,
            retry_interval_seconds=0,
            sleep=lambda _seconds: None,
        )


def test_ensure_bucket_ready_with_zero_attempts_has_no_last_error() -> None:
    client = FakeS3Client()

    with pytest.raises(AppException, match="was not ready after 0 attempts$"):
        provisioning_module._ensure_bucket_ready(
            client,
            bucket="media",
            max_attempts=0,
            retry_interval_seconds=0,
            sleep=lambda _seconds: None,
        )


def test_bucket_error_helpers_cover_owned_and_botocore_errors() -> None:
    owned = _s3_error("BucketAlreadyOwnedByYou", 409)
    endpoint_error = EndpointConnectionError(endpoint_url="http://seaweedfs:8333")

    assert provisioning_module._is_bucket_already_owned(owned)
    assert not provisioning_module._is_bucket_already_owned(_s3_error("Conflict", 409))
    assert provisioning_module._create_bucket_error(OwnedBucketClient(), "media") is None
    assert provisioning_module._is_transient_error(endpoint_error)
    assert provisioning_module._error_code_and_status(endpoint_error) == ("", 0)
    assert "Could not connect" in provisioning_module._describe_error(endpoint_error)


def test_create_bucket_error_returns_non_owned_client_error() -> None:
    error = _s3_error("SlowDown", 503)

    assert provisioning_module._create_bucket_error(FailingCreateClient(error), "media") is error


def _s3_error(code: str, status: int) -> ClientError:
    return ClientError(
        {
            "Error": {"Code": code, "Message": "test error"},
            "ResponseMetadata": {"HTTPStatusCode": status},
        },
        "HeadBucket",
    )


class MismatchingLifecycleClient(FakeS3Client):
    """Client that simulates a storage service returning the wrong policy."""

    def get_bucket_lifecycle_configuration(self, **kwargs: Any) -> Mapping[str, Any]:
        self.last_bucket = str(kwargs["Bucket"])
        return {"Rules": []}


class LifecyclePutErrorClient(FakeS3Client):
    def __init__(self, error: ClientError) -> None:
        super().__init__()
        self.error = error

    def put_bucket_lifecycle_configuration(self, **kwargs: Any) -> Mapping[str, Any]:
        del kwargs
        raise self.error


class MalformedLifecycleClient(FakeS3Client):
    def get_bucket_lifecycle_configuration(self, **kwargs: Any) -> Mapping[str, Any]:
        del kwargs
        return {"Rules": [{"ID": "not-a-contract-rule"}]}


class OwnedBucketClient(FakeS3Client):
    def create_bucket(self, **kwargs: Any) -> Mapping[str, Any]:
        del kwargs
        raise _s3_error("BucketAlreadyOwnedByYou", 409)


class FailingCreateClient(FakeS3Client):
    def __init__(self, error: BotoCoreError | ClientError) -> None:
        super().__init__()
        self.error = error

    def create_bucket(self, **kwargs: Any) -> Mapping[str, Any]:
        del kwargs
        raise self.error
