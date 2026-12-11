from __future__ import annotations

from io import BytesIO

import pytest

from filomesa.domain.services.media_storage import BlobAttributes
from filomesa.domain.value_objects.media_object_key import MediaObjectKey, MediaObjectPrefix
from tests.fakes.media_storage import MediaStorageTestDouble


@pytest.mark.asyncio
async def test_unimplemented_storage_operations_raise_not_implemented() -> None:
    storage = MediaStorageTestDouble()
    key = MediaObjectKey.parse("users/test/media/original.jpg")
    prefix = MediaObjectPrefix.parse("users/test/media/")

    with pytest.raises(NotImplementedError):
        await storage.put(key, BytesIO(b"data"), "image/jpeg", attributes=BlobAttributes())
    with pytest.raises(NotImplementedError):
        await storage.list_objects(prefix)
    with pytest.raises(NotImplementedError):
        await storage.get(key)
    with pytest.raises(NotImplementedError):
        await storage.get_url(key)
    with pytest.raises(NotImplementedError):
        await storage.move(key, key)
    with pytest.raises(NotImplementedError):
        await storage.move_prefix(prefix, prefix)
    with pytest.raises(NotImplementedError):
        await storage.copy_prefix(prefix, prefix)
    with pytest.raises(NotImplementedError):
        await storage.delete(key)
    with pytest.raises(NotImplementedError):
        await storage.delete_prefix(prefix)

    assert await storage.check_health()
