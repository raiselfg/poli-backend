import json
from unittest.mock import Mock

from app.storage.configure import allow_public_read


def test_public_read_keeps_existing_bucket_rules():
    existing = {
        "Version": "2012-10-17",
        "Statement": [
            {
                "Sid": "ExistingRule",
                "Effect": "Allow",
                "Principal": "*",
                "Action": "s3:ListBucket",
                "Resource": "arn:aws:s3:::example",
            }
        ],
    }
    client = Mock()
    client.get_bucket_policy.return_value = {"Policy": json.dumps(existing)}

    allow_public_read(client, "example")

    policy = json.loads(client.put_bucket_policy.call_args.kwargs["Policy"])
    assert existing["Statement"][0] in policy["Statement"]
    assert any(
        statement.get("Action") == "s3:GetObject"
        and statement.get("Resource") == "arn:aws:s3:::example/*"
        for statement in policy["Statement"]
    )


def test_storage_uses_one_endpoint_for_client_and_file_links(monkeypatch):
    from uuid import uuid4

    from app.storage.s3 import S3Storage, StorageSettings

    values = {
        "S3_ENDPOINT_URL": "https://cdn.example.com/",
        "S3_ACCESS_KEY_ID": "test-key",
        "S3_SECRET_ACCESS_KEY": "test-secret",
        "S3_PUBLIC_BUCKET": "public",
        "S3_PRIVATE_BUCKET": "private",
    }
    monkeypatch.delenv("S3_CDN_URL", raising=False)
    for name, value in values.items():
        monkeypatch.setenv(name, value)

    storage = S3Storage(StorageSettings(_env_file=None))
    media_id = uuid4()

    assert storage.client.meta.endpoint_url.rstrip("/") == "https://cdn.example.com"
    assert storage.settings.public_url(f"catalog/{media_id}") == (
        f"https://cdn.example.com/public/catalog/{media_id}"
    )


def test_storage_public_url_override_and_cached_singleton():
    from uuid import uuid4

    from app.storage.s3 import StorageSettings, get_s3_storage

    internal_settings = StorageSettings(
        _env_file=None,
        s3_endpoint_url="http://rustfs:9000",
        s3_public_url="https://s3.example.com/",
        s3_access_key_id="test-key",
        s3_secret_access_key="test-secret",
        s3_public_bucket="public",
        s3_private_bucket="private",
    )
    first = get_s3_storage(internal_settings)
    second = get_s3_storage(internal_settings)
    media_id = uuid4()

    assert first is second
    assert first.client.meta.endpoint_url.rstrip("/") == "http://rustfs:9000"
    assert first.settings.public_url(f"catalog/{media_id}") == (
        f"https://s3.example.com/public/catalog/{media_id}"
    )

    other = get_s3_storage(internal_settings.model_copy(update={"s3_public_bucket": "other"}))
    assert other is not first


def test_blank_optional_urls_do_not_fail_validation(monkeypatch):
    from app.storage.s3 import StorageSettings
    from tests.fakes import make_settings

    monkeypatch.setenv("S3_ENDPOINT_URL", "http://localhost:9000")
    monkeypatch.setenv("S3_PUBLIC_URL", "   ")
    monkeypatch.setenv("S3_ACCESS_KEY_ID", "test-key")
    monkeypatch.setenv("S3_SECRET_ACCESS_KEY", "test-secret")
    monkeypatch.setenv("S3_PUBLIC_BUCKET", "public")
    monkeypatch.setenv("S3_PRIVATE_BUCKET", "private")

    storage_settings = StorageSettings(_env_file=None)
    assert storage_settings.s3_public_url is None

    app_settings = make_settings(web_revalidate_url="", web_revalidate_secret=" ")
    assert app_settings.web_revalidate_url is None
    assert app_settings.web_revalidate_secret is None


def test_startup_checks_buckets_without_changing_policy(monkeypatch):
    from types import SimpleNamespace

    import app.storage.configure as configure

    settings = SimpleNamespace(s3_public_bucket="images", s3_private_bucket="requests")
    client = Mock()
    allow = Mock()
    monkeypatch.setattr(configure, "get_storage_settings", lambda: settings)
    monkeypatch.setattr(configure, "S3Storage", lambda _: SimpleNamespace(client=client))
    monkeypatch.setattr(configure, "allow_public_read", allow)

    configure.check_buckets()

    assert client.head_bucket.call_count == 2
    client.head_bucket.assert_any_call(Bucket="images")
    client.head_bucket.assert_any_call(Bucket="requests")
    allow.assert_not_called()

    configure.main()

    allow.assert_called_once_with(client, "images")
