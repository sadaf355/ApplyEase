import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.dburl import normalize_database_url  # noqa: E402


def test_hosting_provider_urls_use_the_psycopg_driver():
    neon = "postgresql://user:p%40ss@ep-cool-12345-pooler.ap-southeast-1.aws.neon.tech/neondb?sslmode=require"
    assert normalize_database_url(neon) == "postgresql+psycopg://user:p%40ss@ep-cool-12345-pooler.ap-southeast-1.aws.neon.tech/neondb?sslmode=require"
    assert normalize_database_url("postgres://u:p@host/db") == "postgresql+psycopg://u:p@host/db"


def test_explicit_drivers_sqlite_and_empty_values_are_left_alone():
    assert normalize_database_url("postgresql+psycopg://u:p@host/db") == "postgresql+psycopg://u:p@host/db"
    assert normalize_database_url("sqlite:///./applyease.db") == "sqlite:///./applyease.db"
    assert normalize_database_url("  postgres://u:p@host/db  ") == "postgresql+psycopg://u:p@host/db"
    assert normalize_database_url(None) is None and normalize_database_url("") == ""
