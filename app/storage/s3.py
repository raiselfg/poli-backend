import asyncio
import logging
from collections.abc import Coroutine
from typing import Any, BinaryIO

import boto3
from botocore.config import Config
from starlette.concurrency import run_in_threadpool

from app.core.config import Settings

logger = logging.getLogger(__name__)


class S3Storage:
    def __init__(self, settings: Settings):
        self.settings = settings
        self.client = boto3.client(
            "s3",
            endpoint_url=settings.s3_endpoint_url,
            aws_access_key_id=settings.s3_access_key_id.get_secret_value(),
            aws_secret_access_key=settings.s3_secret_access_key.get_secret_value(),
            region_name="eu-central-1",
            config=Config(s3={"addressing_style": "path"}, max_pool_connections=32),
        )

    async def upload(
        self,
        bucket: str,
        key: str,
        file: BinaryIO,
        mime_type: str,
        *,
        cache_control: str | None = None,
    ) -> None:
        headers = {"ContentType": mime_type}
        if cache_control is not None:
            headers["CacheControl"] = cache_control
        await run_in_threadpool(
            self.client.upload_fileobj,
            file,
            bucket,
            key,
            ExtraArgs=headers,
        )

    async def download(self, bucket: str, key: str, file: BinaryIO) -> None:
        await run_in_threadpool(self.client.download_fileobj, bucket, key, file)

    async def delete(self, bucket: str, key: str) -> None:
        await run_in_threadpool(self.client.delete_object, Bucket=bucket, Key=key)

    async def get(self, bucket: str, key: str) -> dict[str, Any]:
        return await run_in_threadpool(self.client.get_object, Bucket=bucket, Key=key)


async def gather_settled[T](*coros: Coroutine[Any, Any, T]) -> list[T]:
    # Wait for all concurrent storage tasks to finish before any rollback cleanup runs.
    results = await asyncio.gather(*coros, return_exceptions=True)
    for result in results:
        if isinstance(result, BaseException):
            raise result
    return results


async def delete_objects(storage: S3Storage, bucket: str, keys: list[str]) -> None:
    if not keys:
        return
    results = await asyncio.gather(
        *(storage.delete(bucket, key) for key in keys),
        return_exceptions=True,
    )
    for key, result in zip(keys, results, strict=True):
        if isinstance(result, BaseException):
            logger.error("Failed to delete storage object %s/%s", bucket, key, exc_info=result)
