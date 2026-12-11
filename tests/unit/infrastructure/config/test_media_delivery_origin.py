"""Tests for media delivery origin derivation."""

from urllib.parse import urlsplit

import boto3
import pytest

from filomesa.infrastructure.config.media_delivery_origin import derive_media_delivery_origin


def _presigned_origin(endpoint_url: str | None, bucket: str, region: str) -> str:
    """Origin of a real boto3 presigned URL; the independent oracle for the derived origin."""
    kwargs = {"endpoint_url": endpoint_url} if endpoint_url else {}
    if region != "auto":
        kwargs["region_name"] = region
    client = boto3.client("s3", aws_access_key_id="key", aws_secret_access_key="secret", **kwargs)  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType]  # boto3 ships no type stubs
    url = str(client.generate_presigned_url("get_object", Params={"Bucket": bucket, "Key": "k"}))  # pyright: ignore[reportUnknownMemberType, reportUnknownArgumentType]  # boto3 ships no type stubs
    parts = urlsplit(url)
    return f"{parts.scheme}://{parts.netloc}"


@pytest.mark.parametrize(
    ("endpoint_url", "region"),
    [
        (None, "us-east-1"),
        (None, "us-west-2"),
        (None, "auto"),
        ("https://s3.us-west-2.amazonaws.com", "us-west-2"),
        ("https://s3.amazonaws.com", "us-east-1"),
        ("http://seaweedfs:8333", "auto"),
        ("https://acct.example", "auto"),
        ("https://minio.example:9000", "us-east-1"),
    ],
)
def test_derived_origin_matches_real_presigned_url(endpoint_url: str | None, region: str) -> None:
    derived = derive_media_delivery_origin(endpoint_url=endpoint_url, bucket="media")

    assert derived == _presigned_origin(endpoint_url, "media", region)


@pytest.mark.parametrize(
    ("endpoint_url", "expected"),
    [
        ("https://acct.example/", "https://acct.example"),
        ("https://minio.example:9000/some/path", "https://minio.example:9000"),
        ("not a url", None),
        ("ftp://files.example", None),
    ],
)
def test_derive_media_delivery_origin_normalizes_endpoint(endpoint_url: str, expected: str | None) -> None:
    assert derive_media_delivery_origin(endpoint_url=endpoint_url, bucket="media") == expected


@pytest.mark.parametrize("endpoint_url", ["http://minio.example:notaport", "http://minio.example:99999", "http://"])
def test_derive_media_delivery_origin_returns_none_for_unparsable_authority(endpoint_url: str) -> None:
    assert derive_media_delivery_origin(endpoint_url=endpoint_url, bucket="media") is None
