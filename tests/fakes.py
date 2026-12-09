from app.core.config import Settings


def make_settings(**overrides) -> Settings:
    values = dict(
        app_env="development",
        pg_user="test",
        pg_password="test",
        pg_db="test",
        pg_port=5432,
        pg_host="localhost",
        allowed_origins=["https://app.example.com"],
        allow_insecure_cookies=False,
        session_ttl_seconds=2592000,
        is_register_disable=False,
        s3_endpoint_url="http://localhost:9000",
        s3_access_key_id="test-key",
        s3_secret_access_key="test-secret",
        s3_public_bucket="public",
        s3_private_bucket="private",
    )
    values.update(overrides)
    return Settings(_env_file=None, **values)
