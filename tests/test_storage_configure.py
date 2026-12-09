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


def test_storage_uses_one_endpoint_for_client_and_file_links():
    from uuid import uuid4

    from app.storage.s3 import S3Storage
    from tests.fakes import make_settings

    storage = S3Storage(make_settings(s3_endpoint_url="https://cdn.example.com/"))
    media_id = uuid4()

    assert storage.client.meta.endpoint_url.rstrip("/") == "https://cdn.example.com"
    assert storage.settings.public_url(f"catalog/{media_id}") == (
        f"https://cdn.example.com/public/catalog/{media_id}"
    )


def test_storage_public_url_override():
    from uuid import uuid4

    from app.storage.s3 import S3Storage
    from tests.fakes import make_settings

    storage = S3Storage(
        make_settings(
            s3_endpoint_url="http://rustfs:9000",
            s3_public_url="https://s3.example.com/",
        )
    )
    media_id = uuid4()

    assert storage.client.meta.endpoint_url.rstrip("/") == "http://rustfs:9000"
    assert storage.settings.public_url(f"catalog/{media_id}") == (
        f"https://s3.example.com/public/catalog/{media_id}"
    )


def test_blank_optional_urls_do_not_fail_validation():
    from tests.fakes import make_settings

    app_settings = make_settings(
        s3_public_url="   ",
        web_revalidate_url="",
        web_revalidate_secret=" ",
    )
    assert app_settings.s3_public_url is None
    assert app_settings.web_revalidate_url is None
    assert app_settings.web_revalidate_secret is None


def test_startup_checks_buckets_without_changing_policy(monkeypatch):
    from types import SimpleNamespace

    import app.storage.configure as configure

    settings = SimpleNamespace(s3_public_bucket="images", s3_private_bucket="requests")
    client = Mock()
    storage = SimpleNamespace(settings=settings, client=client)
    allow = Mock()
    monkeypatch.setattr(configure, "get_settings", lambda: settings)
    monkeypatch.setattr(configure, "S3Storage", lambda _: storage)
    monkeypatch.setattr(configure, "allow_public_read", allow)

    configure.check_buckets(storage)

    assert client.head_bucket.call_count == 2
    client.head_bucket.assert_any_call(Bucket="images")
    client.head_bucket.assert_any_call(Bucket="requests")
    allow.assert_not_called()

    configure.main()

    allow.assert_called_once_with(client, "images")
