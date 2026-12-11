"""In-memory media storage fake for tests outside S3 integration coverage."""

from datetime import UTC, datetime
from typing import BinaryIO

from filomesa.domain.services.media_storage import (
    AudioProperties,
    BlobAttributes,
    ImageProperties,
    MediaObjectInfo,
    MediaObjectPage,
    MediaStorageInterface,
    StorageWriteHealthResult,
    StorageWriteHealthStatus,
)
from filomesa.domain.value_objects.identifiers import DurationSeconds
from filomesa.domain.value_objects.media_object_key import MediaObjectKey, MediaObjectPrefix


class MediaStorageTestDouble(MediaStorageInterface):
    """Base for storage test doubles that only implement selected operations."""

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
        del key, data, content_type, attributes, image_properties, audio_properties
        raise NotImplementedError

    async def list_objects(
        self,
        prefix: MediaObjectPrefix | None = None,
        *,
        limit: int = 100,
        cursor: str | None = None,
    ) -> MediaObjectPage:
        del prefix, limit, cursor
        raise NotImplementedError

    async def get(self, key: MediaObjectKey) -> bytes:
        del key
        raise NotImplementedError

    async def get_url(self, key: MediaObjectKey, expires_in: DurationSeconds | None = None) -> str:
        del key, expires_in
        raise NotImplementedError

    async def move(self, src_key: MediaObjectKey, dst_key: MediaObjectKey) -> None:
        del src_key, dst_key
        raise NotImplementedError

    async def move_prefix(self, src_prefix: MediaObjectPrefix, dst_prefix: MediaObjectPrefix) -> None:
        del src_prefix, dst_prefix
        raise NotImplementedError

    async def copy_prefix(self, src_prefix: MediaObjectPrefix, dst_prefix: MediaObjectPrefix) -> None:
        del src_prefix, dst_prefix
        raise NotImplementedError

    async def delete(self, key: MediaObjectKey) -> None:
        del key
        raise NotImplementedError

    async def delete_prefix(self, prefix: MediaObjectPrefix) -> None:
        del prefix
        raise NotImplementedError

    async def check_health(self) -> bool:
        return True

    async def check_write_health(self) -> StorageWriteHealthResult:
        return StorageWriteHealthResult(status=StorageWriteHealthStatus.OK)


class FakeMediaStorage:
    """Deterministic in-memory implementation of the media storage contract."""

    def __init__(self) -> None:
        self.objects: dict[str, bytes] = {}
        self.content_types: dict[str, str] = {}
        self.attributes: dict[str, BlobAttributes] = {}
        self.image_properties: dict[str, ImageProperties | None] = {}
        self.audio_properties: dict[str, AudioProperties | None] = {}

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
        value = MediaObjectKey.parse(key).to_wire_value()
        self.objects[value] = data.read()
        self.content_types[value] = content_type
        self.attributes[value] = attributes
        self.image_properties[value] = image_properties
        self.audio_properties[value] = audio_properties

    async def list_objects(
        self,
        prefix: MediaObjectPrefix | None = None,
        *,
        limit: int = 100,
        cursor: str | None = None,
    ) -> MediaObjectPage:
        prefix_value = MediaObjectPrefix.parse(prefix).to_wire_value() if prefix is not None else ""
        keys = sorted(key for key in self.objects if key.startswith(prefix_value))
        start = int(cursor) if cursor is not None else 0
        selected = keys[start : start + limit]
        items = tuple(
            MediaObjectInfo(
                key=MediaObjectKey(key),
                size_bytes=len(self.objects[key]),
                last_modified=datetime.now(UTC),
                content_type=self.content_types[key],
                attributes=self.attributes[key],
                image_properties=self.image_properties[key],
                audio_properties=self.audio_properties[key],
            )
            for key in selected
        )
        next_index = start + len(selected)
        return MediaObjectPage(items=items, next_cursor=str(next_index) if next_index < len(keys) else None)

    async def get(self, key: MediaObjectKey) -> bytes:
        return self.objects[MediaObjectKey.parse(key).to_wire_value()]

    async def get_url(self, key: MediaObjectKey, expires_in: DurationSeconds | None = None) -> str:  # noqa: ARG002
        value = MediaObjectKey.parse(key).to_wire_value()
        return f"https://storage.test/{value}"

    async def move(self, src_key: MediaObjectKey, dst_key: MediaObjectKey) -> None:
        source = MediaObjectKey.parse(src_key).to_wire_value()
        destination = MediaObjectKey.parse(dst_key).to_wire_value()
        self._copy(source, destination)
        self._delete_value(source)

    async def move_prefix(self, src_prefix: MediaObjectPrefix, dst_prefix: MediaObjectPrefix) -> None:
        source = MediaObjectPrefix.parse(src_prefix).to_wire_value()
        destination = MediaObjectPrefix.parse(dst_prefix).to_wire_value()
        for key in tuple(self.objects):
            if key.startswith(source):
                await self.move(MediaObjectKey(key), MediaObjectKey(destination + key[len(source) :]))

    async def copy_prefix(self, src_prefix: MediaObjectPrefix, dst_prefix: MediaObjectPrefix) -> None:
        source = MediaObjectPrefix.parse(src_prefix).to_wire_value()
        destination = MediaObjectPrefix.parse(dst_prefix).to_wire_value()
        for key in tuple(self.objects):
            if key.startswith(source):
                self._copy(key, destination + key[len(source) :])

    async def delete(self, key: MediaObjectKey) -> None:
        self._delete_value(MediaObjectKey.parse(key).to_wire_value())

    async def delete_prefix(self, prefix: MediaObjectPrefix) -> None:
        value = MediaObjectPrefix.parse(prefix).to_wire_value()
        for key in tuple(self.objects):
            if key.startswith(value):
                self._delete_value(key)

    async def check_health(self) -> bool:
        return True

    async def check_write_health(self) -> StorageWriteHealthResult:
        return StorageWriteHealthResult(status=StorageWriteHealthStatus.OK)

    def contains(self, key: MediaObjectKey | str) -> bool:
        value = MediaObjectKey.parse(key).to_wire_value()
        return value in self.objects

    def contains_prefix(self, prefix: MediaObjectPrefix | str) -> bool:
        value = MediaObjectPrefix.parse(prefix).to_wire_value()
        return any(key.startswith(value) for key in self.objects)

    def _copy(self, source: str, destination: str) -> None:
        self.objects[destination] = self.objects[source]
        self.content_types[destination] = self.content_types[source]
        self.attributes[destination] = self.attributes[source]
        self.image_properties[destination] = self.image_properties[source]
        self.audio_properties[destination] = self.audio_properties[source]

    def _delete_value(self, key: str) -> None:
        self.objects.pop(key, None)
        self.content_types.pop(key, None)
        self.attributes.pop(key, None)
        self.image_properties.pop(key, None)
        self.audio_properties.pop(key, None)
