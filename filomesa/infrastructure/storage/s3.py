"""S3-compatible object storage implementation using aioboto3."""

from __future__ import annotations

from typing import Any, BinaryIO

from pydantic import TypeAdapter

from filomesa.domain.constants import PaginationSettings
from filomesa.domain.services.media_storage import (
    AudioProperties,
    BlobAttributes,
    ImageProperties,
    MediaObjectInfo,
    MediaObjectPage,
    StorageWriteHealthResult,
)
from filomesa.domain.value_objects.identifiers import DurationSeconds
from filomesa.domain.value_objects.media_object_key import MediaObjectKey, MediaObjectPrefix
from filomesa.infrastructure.config.models import StorageSettings
from filomesa.infrastructure.storage._s3_helpers import (
    coerce_datetime,
    coerce_str,
    copy_object_kwargs,
    decode_storage_metadata,
    encode_storage_metadata,
    object_tagging_for_key,
    paginate_prefix,
)
from filomesa.infrastructure.storage._s3_write_health import check_s3_write_health

# aioboto3 has no upstream type stubs; all pyright suppressions below are permanent.
_AIOBOTO3_NO_STUBS = "aioboto3 ships no type stubs"
_S3_CONTENTS_ADAPTER: TypeAdapter[list[dict[str, Any]]] = TypeAdapter(list[dict[str, Any]])
_S3_RESPONSE_ADAPTER: TypeAdapter[dict[str, Any]] = TypeAdapter(dict[str, Any])


class S3StorageService:
    """S3-compatible storage backed by aioboto3.

    Works with AWS S3, Cloudflare R2, and SeaweedFS (via endpoint_url).
    """

    def __init__(self, settings: StorageSettings) -> None:
        assert settings.bucket is not None
        self._settings = settings
        self._bucket = settings.bucket

    def _client_kwargs(self) -> dict[str, Any]:
        kwargs: dict[str, Any] = {}
        if self._settings.endpoint_url:
            kwargs["endpoint_url"] = self._settings.endpoint_url
        if self._settings.access_key_id:
            kwargs["aws_access_key_id"] = self._settings.access_key_id.get_secret_value()
        if self._settings.secret_access_key:
            kwargs["aws_secret_access_key"] = self._settings.secret_access_key.get_secret_value()
        if self._settings.region and self._settings.region != "auto":
            kwargs["region_name"] = self._settings.region
        return kwargs

    async def put(
        self,
        key: MediaObjectKey,
        data: BinaryIO,
        content_type: str,
        *,
        attributes: BlobAttributes,
        image_properties: ImageProperties | None = None,
        audio_properties: AudioProperties | None = None,
    ) -> None:
        import aioboto3  # pyright: ignore[reportMissingModuleSource]  # aioboto3 ships no type stubs

        extra_args: dict[str, Any] = {"ContentType": content_type}
        storage_metadata = encode_storage_metadata(
            attributes,
            image_properties=image_properties,
            audio_properties=audio_properties,
        )
        if storage_metadata:
            extra_args["Metadata"] = storage_metadata
        wire_key = MediaObjectKey.parse(key).to_wire_value()
        tagging = object_tagging_for_key(wire_key)
        if tagging is not None:
            extra_args["Tagging"] = tagging

        session = aioboto3.Session()
        async with session.client("s3", **self._client_kwargs()) as s3:  # pyright: ignore[reportUnknownMemberType, reportGeneralTypeIssues, reportUnknownVariableType]  # aioboto3 ships no type stubs
            await s3.upload_fileobj(data, self._bucket, wire_key, ExtraArgs=extra_args)  # pyright: ignore[reportUnknownMemberType]  # aioboto3 ships no type stubs

    async def list_objects(
        self,
        prefix: MediaObjectPrefix | None = None,
        *,
        limit: int = PaginationSettings.DEFAULT_LIMIT,
        cursor: str | None = None,
    ) -> MediaObjectPage:
        import aioboto3  # pyright: ignore[reportMissingModuleSource]  # aioboto3 ships no type stubs

        safe_limit = max(1, limit)
        kwargs: dict[str, Any] = {
            "Bucket": self._bucket,
            "Prefix": MediaObjectPrefix.parse(prefix).to_wire_value() if prefix is not None else "",
            "MaxKeys": safe_limit,
        }
        if cursor:
            kwargs["ContinuationToken"] = cursor

        session = aioboto3.Session()
        async with session.client("s3", **self._client_kwargs()) as s3:  # pyright: ignore[reportUnknownMemberType, reportGeneralTypeIssues, reportUnknownVariableType]  # aioboto3 ships no type stubs
            page = await s3.list_objects_v2(**kwargs)  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType]  # aioboto3 ships no type stubs
            contents = _S3_CONTENTS_ADAPTER.validate_python(page.get("Contents", []))  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType]  # aioboto3 ships no type stubs
            items: list[MediaObjectInfo] = []
            for obj in contents:
                obj_key = MediaObjectKey(str(obj["Key"]))
                head = _S3_RESPONSE_ADAPTER.validate_python(await s3.head_object(Bucket=self._bucket, Key=obj_key))  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType]  # aioboto3 ships no type stubs
                attributes, image_props, audio_props = decode_storage_metadata(head.get("Metadata") or {})
                items.append(
                    MediaObjectInfo(
                        key=obj_key,
                        size_bytes=int(obj.get("Size", 0)),
                        last_modified=coerce_datetime(obj.get("LastModified")),
                        content_type=coerce_str(head.get("ContentType")),
                        attributes=attributes,
                        image_properties=image_props,
                        audio_properties=audio_props,
                    )
                )
            return MediaObjectPage(
                items=tuple(items),
                next_cursor=coerce_str(_S3_RESPONSE_ADAPTER.validate_python(page).get("NextContinuationToken")),  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType]  # aioboto3 ships no type stubs
            )

    async def get(self, key: MediaObjectKey) -> bytes:
        import aioboto3  # pyright: ignore[reportMissingModuleSource]  # aioboto3 ships no type stubs

        session = aioboto3.Session()
        async with session.client("s3", **self._client_kwargs()) as s3:  # pyright: ignore[reportUnknownMemberType, reportGeneralTypeIssues, reportUnknownVariableType]  # aioboto3 ships no type stubs
            response = await s3.get_object(Bucket=self._bucket, Key=MediaObjectKey.parse(key).to_wire_value())  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType]  # aioboto3 ships no type stubs
            async with response["Body"] as stream:  # pyright: ignore[reportUnknownVariableType]  # aioboto3 ships no type stubs
                return await stream.read()  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType]  # aioboto3 ships no type stubs

    async def get_url(self, key: MediaObjectKey, expires_in: DurationSeconds | None = None) -> str:
        import aioboto3  # pyright: ignore[reportMissingModuleSource]  # aioboto3 ships no type stubs

        wire_key = MediaObjectKey.parse(key).to_wire_value()
        ttl = expires_in if expires_in is not None else self._settings.presigned_url_expires_seconds
        session = aioboto3.Session()
        async with session.client("s3", **self._client_kwargs()) as s3:  # pyright: ignore[reportUnknownMemberType, reportGeneralTypeIssues, reportUnknownVariableType]  # aioboto3 ships no type stubs
            raw = await s3.generate_presigned_url(  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType]  # aioboto3 ships no type stubs
                "get_object",
                Params={"Bucket": self._bucket, "Key": wire_key},
                ExpiresIn=ttl,
            )
            return str(raw)  # pyright: ignore[reportUnknownArgumentType]  # aioboto3 ships no type stubs

    async def move(self, src_key: MediaObjectKey, dst_key: MediaObjectKey) -> None:
        """Move an object with metadata preserved and destination tags replaced."""
        import aioboto3  # pyright: ignore[reportMissingModuleSource]  # aioboto3 ships no type stubs

        session = aioboto3.Session()
        async with session.client("s3", **self._client_kwargs()) as s3:  # pyright: ignore[reportUnknownMemberType, reportGeneralTypeIssues, reportUnknownVariableType]  # aioboto3 ships no type stubs
            await s3.copy_object(  # pyright: ignore[reportUnknownMemberType]  # aioboto3 ships no type stubs
                **copy_object_kwargs(
                    self._bucket,
                    MediaObjectKey.parse(src_key).to_wire_value(),
                    MediaObjectKey.parse(dst_key).to_wire_value(),
                )
            )
            await s3.delete_object(  # pyright: ignore[reportUnknownMemberType]  # aioboto3 ships no type stubs
                Bucket=self._bucket,
                Key=MediaObjectKey.parse(src_key).to_wire_value(),
            )

    async def move_prefix(self, src_prefix: MediaObjectPrefix, dst_prefix: MediaObjectPrefix) -> None:
        """Move a prefix with metadata preserved and destination tags replaced."""
        import aioboto3  # pyright: ignore[reportMissingModuleSource]  # aioboto3 ships no type stubs

        session = aioboto3.Session()
        async with session.client("s3", **self._client_kwargs()) as s3:  # pyright: ignore[reportUnknownMemberType, reportGeneralTypeIssues, reportUnknownVariableType]  # aioboto3 ships no type stubs
            src_wire = MediaObjectPrefix.parse(src_prefix).to_wire_value()
            dst_wire = MediaObjectPrefix.parse(dst_prefix).to_wire_value()
            async for page in paginate_prefix(s3, self._bucket, src_wire):  # pyright: ignore[reportUnknownArgumentType]  # aioboto3 ships no type stubs
                contents: list[dict[str, Any]] = page.get("Contents", [])  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType]  # aioboto3 ships no type stubs
                if not contents:
                    continue
                for obj in contents:  # pyright: ignore[reportUnknownVariableType]  # aioboto3 lacks type stubs
                    src_key = str(obj["Key"])  # pyright: ignore[reportUnknownVariableType, reportUnknownArgumentType, reportUnknownMemberType]  # aioboto3 lacks type stubs
                    dst_key = dst_wire + src_key[len(src_wire) :]
                    await s3.copy_object(**copy_object_kwargs(self._bucket, src_key, dst_key))  # pyright: ignore[reportUnknownMemberType]  # aioboto3 ships no type stubs
                    await s3.delete_object(Bucket=self._bucket, Key=src_key)  # pyright: ignore[reportUnknownMemberType]  # aioboto3 ships no type stubs

    async def copy_prefix(self, src_prefix: MediaObjectPrefix, dst_prefix: MediaObjectPrefix) -> None:
        """Copy a prefix with metadata preserved and destination tags replaced."""
        import aioboto3  # pyright: ignore[reportMissingModuleSource]  # aioboto3 ships no type stubs

        session = aioboto3.Session()
        async with session.client("s3", **self._client_kwargs()) as s3:  # pyright: ignore[reportUnknownMemberType, reportGeneralTypeIssues, reportUnknownVariableType]  # aioboto3 ships no type stubs
            src_wire = MediaObjectPrefix.parse(src_prefix).to_wire_value()
            dst_wire = MediaObjectPrefix.parse(dst_prefix).to_wire_value()
            async for page in paginate_prefix(s3, self._bucket, src_wire):  # pyright: ignore[reportUnknownArgumentType]  # aioboto3 ships no type stubs
                contents: list[dict[str, Any]] = page.get("Contents", [])  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType]  # aioboto3 ships no type stubs
                if not contents:
                    continue
                for obj in contents:  # pyright: ignore[reportUnknownVariableType]  # aioboto3 lacks type stubs
                    src_key = str(obj["Key"])  # pyright: ignore[reportUnknownVariableType, reportUnknownArgumentType, reportUnknownMemberType]  # aioboto3 lacks type stubs
                    dst_key = dst_wire + src_key[len(src_wire) :]
                    await s3.copy_object(**copy_object_kwargs(self._bucket, src_key, dst_key))  # pyright: ignore[reportUnknownMemberType]  # aioboto3 ships no type stubs

    async def delete(self, key: MediaObjectKey) -> None:
        import aioboto3  # pyright: ignore[reportMissingModuleSource]  # aioboto3 ships no type stubs

        session = aioboto3.Session()
        async with session.client("s3", **self._client_kwargs()) as s3:  # pyright: ignore[reportUnknownMemberType, reportGeneralTypeIssues, reportUnknownVariableType]  # aioboto3 ships no type stubs
            await s3.delete_object(Bucket=self._bucket, Key=MediaObjectKey.parse(key).to_wire_value())  # pyright: ignore[reportUnknownMemberType]  # aioboto3 ships no type stubs

    async def check_health(self) -> bool:
        import aioboto3  # pyright: ignore[reportMissingModuleSource]  # aioboto3 ships no type stubs

        try:
            session = aioboto3.Session()
            async with session.client("s3", **self._client_kwargs()) as s3:  # pyright: ignore[reportUnknownMemberType, reportGeneralTypeIssues, reportUnknownVariableType]  # aioboto3 ships no type stubs
                await s3.head_bucket(Bucket=self._bucket)  # pyright: ignore[reportUnknownMemberType]  # aioboto3 ships no type stubs
            return True
        except Exception:
            # Health callers expose only the closed boolean contract. Do not log
            # the exception here because it can contain endpoint, bucket, or
            # credential-adjacent connection details.
            return False

    async def check_write_health(self) -> StorageWriteHealthResult:
        """Verify object write and delete permissions using a reserved probe key."""
        return await check_s3_write_health(self._bucket, self._client_kwargs())

    async def delete_prefix(self, prefix: MediaObjectPrefix) -> None:
        import aioboto3  # pyright: ignore[reportMissingModuleSource]  # aioboto3 ships no type stubs

        session = aioboto3.Session()
        async with session.client("s3", **self._client_kwargs()) as s3:  # pyright: ignore[reportUnknownMemberType, reportGeneralTypeIssues, reportUnknownVariableType]  # aioboto3 ships no type stubs
            async for page in paginate_prefix(s3, self._bucket, MediaObjectPrefix.parse(prefix).to_wire_value()):  # pyright: ignore[reportUnknownArgumentType]  # aioboto3 ships no type stubs
                contents: list[dict[str, Any]] = page.get("Contents", [])  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType]  # aioboto3 ships no type stubs
                if not contents:
                    continue
                objects: list[dict[str, str]] = [{"Key": str(obj["Key"])} for obj in contents]  # pyright: ignore[reportUnknownVariableType, reportUnknownArgumentType]  # aioboto3 ships no type stubs
                await s3.delete_objects(Bucket=self._bucket, Delete={"Objects": objects})  # pyright: ignore[reportUnknownMemberType]  # aioboto3 ships no type stubs
