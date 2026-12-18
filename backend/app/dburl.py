"""Database URL helpers (pure functions, no dependencies)."""


def normalize_database_url(url: str | None) -> str | None:
    """Hosting providers hand out `postgres://` or `postgresql://` URLs. SQLAlchemy would then look for the
    psycopg2 driver, which this project does not use, so point those URLs at psycopg 3 explicitly."""
    if not url:
        return url
    cleaned = url.strip()
    for prefix in ("postgres://", "postgresql://"):
        if cleaned.startswith(prefix):
            return "postgresql+psycopg://" + cleaned[len(prefix):]
    return cleaned
