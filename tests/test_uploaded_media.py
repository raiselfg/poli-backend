from io import BytesIO
from unittest.mock import AsyncMock, Mock, call

import pytest
from PIL import Image
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.services.media import MediaService


async def test_database_failure_after_upload():
    db = AsyncMock(spec=AsyncSession)
    storage = Mock(upload=AsyncMock(), delete=AsyncMock())
    storage.settings.s3_public_bucket = "public"
    calls = Mock()
    calls.attach_mock(storage.upload, "upload")
    calls.attach_mock(db.commit, "commit")
    calls.attach_mock(db.rollback, "rollback")
    calls.attach_mock(storage.delete, "delete")

    error = IntegrityError(None, None, Exception())
    db.commit.side_effect = error

    with BytesIO() as stream, pytest.raises(IntegrityError) as exc:
        Image.new("RGB", (900, 600)).save(stream, format="PNG")
        await MediaService(db, storage).upload(stream, "image.png", "Alt")

    assert exc.value is error
    assert [item[0] for item in calls.mock_calls] == [
        "upload",
        "upload",
        "upload",
        "commit",
        "rollback",
        "delete",
        "delete",
        "delete",
    ]
    assert storage.delete.await_args_list == [
        call(*upload.args[:2]) for upload in storage.upload.await_args_list
    ]
