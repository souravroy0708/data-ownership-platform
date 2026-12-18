"""Settings must accept the formats people actually put in .env files."""

import pytest

from app.core.config import Settings


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("http://localhost:5173,http://localhost:8080", ["http://localhost:5173", "http://localhost:8080"]),
        ("http://localhost:8080", ["http://localhost:8080"]),
        (" http://a.example , http://b.example ", ["http://a.example", "http://b.example"]),
        ('["http://a.example","http://b.example"]', ["http://a.example", "http://b.example"]),
        ("", []),
    ],
)
def test_cors_origins_from_env(monkeypatch, raw, expected):
    monkeypatch.setenv("CORS_ORIGINS", raw)
    assert Settings(_env_file=None).cors_origins == expected


def test_empty_optional_values_mean_unset(monkeypatch):
    for key in (
        "S3_ENDPOINT_URL",
        "S3_ACCESS_KEY",
        "S3_SECRET_KEY",
        "BOOTSTRAP_ADMIN_EMAIL",
        "BOOTSTRAP_ADMIN_PASSWORD",
    ):
        monkeypatch.setenv(key, "")
    s = Settings(_env_file=None)
    assert s.s3_endpoint_url is None and s.s3_access_key is None and s.bootstrap_admin_email is None


def test_env_example_parses(monkeypatch):
    """The shipped .env.example must load as-is (after secrets are filled)."""
    from pathlib import Path

    example = Path(__file__).resolve().parents[2] / ".env.example"
    monkeypatch.delenv("DATABASE_URL", raising=False)
    s = Settings(_env_file=str(example))
    assert s.cors_origins == ["http://localhost:5173", "http://localhost:8080"]
    assert s.storage_backend == "local" and s.s3_endpoint_url is None
