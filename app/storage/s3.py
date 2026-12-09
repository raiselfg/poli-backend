import asyncio
import logging
from collections.abc import Coroutine
from functools import lru_cache
from typing import Any, BinaryIO
from urllib.parse import urlsplit

import boto3
from botocore.config import Config
from pydantic import SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from starlette.concurrency import run_in_threadpool

logger = logging.getLogger(__name__)


class StorageSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env", extra="ignore", hide_input_in_errors=True, frozen=True
    )

    s3_endpoint_url: str
    s3_public_url: str | None = None
    s3_access_key_id: SecretStr
    s3_secret_access_key: SecretStr
    s3_public_bucket: str
    s3_private_bucket: str

    @field_validator("s3_public_url", mode="before")
    @classmethod
    def blank_public_url_as_none(cls, value: object) -> object:
        if isinstance(value, str) and not value.strip():
            return None
        return value

    @model_validator(mode="after")
    def validate_urls(self):
        for raw_url, label in (
            (self.s3_endpoint_url, "S3 endpoint"),
            (self.s3_public_url, "S3 public URL"),
        ):
            if raw_url is None:
                continue
            parts = urlsplit(raw_url)
            if (
                parts.scheme not in {"http", "https"}
                or not parts.netloc
                or parts.query
                or parts.fragment
            ):
                raise ValueError(f"{label} must be an absolute HTTP(S) URL")
        if self.s3_public_bucket == self.s3_private_bucket:
            raise ValueError("Public and private buckets must differ")
        return self

    def public_url(self, object_key: str) -> str:
        base = (self.s3_public_url or self.s3_endpoint_url).rstrip("/")
        return f"{base}/{self.s3_public_bucket}/{object_key}"


@lru_cache
def get_storage_settings() -> StorageSettings:
    return StorageSettings()


class S3Storage:
    def __init__(self, settings: StorageSettings):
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


@lru_cache(maxsize=1)
def _create_s3_storage(settings: StorageSettings) -> S3Storage:
    return S3Storage(settings)


def get_s3_storage(settings: StorageSettings | None = None) -> S3Storage:
    return _create_s3_storage(settings or get_storage_settings())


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
