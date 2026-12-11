"""Integration tests for media lifecycle orchestration with a storage fake."""

import io
from uuid import UUID

import pytest

from filomesa.domain.services.media_storage import BlobAttributes
from filomesa.domain.value_objects.media_constraints import MediaKeyBuilder, UploadPurpose
from filomesa.domain.value_objects.media_object_key import MediaObjectKey
from tests.fakes.media_storage import FakeMediaStorage


@pytest.fixture
def storage() -> FakeMediaStorage:
    return FakeMediaStorage()


class TestMediaLifecycle:
    user_id = UUID("123e4567-e89b-12d3-a456-426614174000")
    message_id = UUID("55555555-5555-4555-8555-555555555555")
    part_a_id = UUID("99999999-9999-4999-8999-999999999991")
    part_b_id = UUID("99999999-9999-4999-8999-999999999992")

    @pytest.mark.asyncio
    async def test_move_prefix_preserves_content_type(self, storage: FakeMediaStorage) -> None:
        src_key = MediaKeyBuilder.pending(self.user_id, UploadPurpose.VISION, "upload456", "original", "jpg")
        dst_prefix = MediaKeyBuilder.message_prefix(self.user_id, self.message_id, self.part_a_id)
        dst_key = MediaObjectKey.parse(f"{dst_prefix.to_wire_value()}upload456.original.jpg")

        await storage.put(src_key, io.BytesIO(b"dummy image data"), "image/jpeg", attributes=BlobAttributes())
        await storage.move_prefix(
            MediaKeyBuilder.pending_prefix(self.user_id, UploadPurpose.VISION, "upload456"),
            dst_prefix,
        )

        assert not storage.contains(src_key)
        assert await storage.get(dst_key) == b"dummy image data"
        assert storage.content_types[dst_key.to_wire_value()] == "image/jpeg"

    @pytest.mark.asyncio
    async def test_move_prefix_moves_multiple_variants(self, storage: FakeMediaStorage) -> None:
        src_prefix = MediaKeyBuilder.pending_prefix(self.user_id, UploadPurpose.VISION, "upload456")
        dst_prefix = MediaKeyBuilder.message_prefix(self.user_id, self.message_id, self.part_a_id)
        original = MediaObjectKey.parse(f"{src_prefix.to_wire_value()}upload456.original.jpg")
        resized = MediaObjectKey.parse(f"{src_prefix.to_wire_value()}upload456.resized.jpg")

        await storage.put(original, io.BytesIO(b"original data"), "image/jpeg", attributes=BlobAttributes())
        await storage.put(resized, io.BytesIO(b"resized data"), "image/jpeg", attributes=BlobAttributes())
        await storage.move_prefix(src_prefix, dst_prefix)

        assert not storage.contains_prefix(src_prefix)
        assert (
            await storage.get(MediaObjectKey.parse(f"{dst_prefix.to_wire_value()}upload456.original.jpg"))
            == b"original data"
        )
        assert (
            await storage.get(MediaObjectKey.parse(f"{dst_prefix.to_wire_value()}upload456.resized.jpg"))
            == b"resized data"
        )

    @pytest.mark.asyncio
    async def test_delete_prefix_message_cleanup(self, storage: FakeMediaStorage) -> None:
        await storage.put(
            MediaKeyBuilder.message(self.user_id, self.message_id, self.part_a_id, "original", "jpg"),
            io.BytesIO(b"a"),
            "image/jpeg",
            attributes=BlobAttributes(),
        )
        await storage.put(
            MediaKeyBuilder.message(self.user_id, self.message_id, self.part_b_id, "original", "jpg"),
            io.BytesIO(b"b"),
            "image/jpeg",
            attributes=BlobAttributes(),
        )

        message_prefix = MediaKeyBuilder.message_prefix(self.user_id, self.message_id)
        await storage.delete_prefix(message_prefix)

        assert not storage.contains_prefix(message_prefix)

    @pytest.mark.asyncio
    async def test_delete_prefix_preserves_sibling_part(self, storage: FakeMediaStorage) -> None:
        part_a = MediaKeyBuilder.message(self.user_id, self.message_id, self.part_a_id, "original", "jpg")
        part_b = MediaKeyBuilder.message(self.user_id, self.message_id, self.part_b_id, "original", "jpg")
        await storage.put(part_a, io.BytesIO(b"a"), "image/jpeg", attributes=BlobAttributes())
        await storage.put(part_b, io.BytesIO(b"b"), "image/jpeg", attributes=BlobAttributes())

        await storage.delete_prefix(MediaKeyBuilder.message_prefix(self.user_id, self.message_id, self.part_a_id))

        assert not storage.contains(part_a)
        assert storage.contains(part_b)

    @pytest.mark.asyncio
    async def test_delete_prefix_user_cleanup(self, storage: FakeMediaStorage) -> None:
        await storage.put(
            MediaKeyBuilder.pending(self.user_id, UploadPurpose.VISION, "upload1", "original", "jpg"),
            io.BytesIO(b"p"),
            "image/jpeg",
            attributes=BlobAttributes(),
        )
        await storage.put(
            MediaKeyBuilder.message(self.user_id, self.message_id, self.part_a_id, "original", "jpg"),
            io.BytesIO(b"m"),
            "image/jpeg",
            attributes=BlobAttributes(),
        )
        await storage.put(
            MediaKeyBuilder.generated(self.user_id, self.message_id, self.part_a_id, "original", "jpg"),
            io.BytesIO(b"g"),
            "image/jpeg",
            attributes=BlobAttributes(),
        )

        user_prefix = MediaKeyBuilder.user_prefix(self.user_id)
        await storage.delete_prefix(user_prefix)

        assert not storage.contains_prefix(user_prefix)
