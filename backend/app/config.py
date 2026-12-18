from functools import lru_cache

from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from .dburl import normalize_database_url

DEV_JWT_SECRET = "dev-only-secret-change-me-before-any-real-use"


class Settings(BaseSettings):
    environment: str = "development"
    # SQLite by default so the API runs with no extra services.
    # Docker Compose and CI point this at PostgreSQL.
    database_url: str = "sqlite:///./applyease.db"
    # Optional second URL used only for migrations. On Neon, put the direct (non-pooled) address here and the
    # pooled one in DATABASE_URL.
    database_url_direct: str | None = None
    auto_seed: bool = True
    # Apply Alembic migrations on startup. Set to false to use create_all instead (quick local experiments).
    auto_migrate: bool = True
    log_level: str = "INFO"
    # Shared throttle store for several API processes. Needs `pip install -r requirements-redis.txt`.
    redis_url: str | None = None
    max_sessions_per_user: int = 10
    # Abuse limits for a public demo. 0 means "no cap" where a cap is optional.
    register_per_hour: int = 5
    upload_per_hour: int = 10
    import_per_hour: int = 20
    max_users: int = 0
    ai_daily_limit: int = 0
    # Protects /__admin__/reset-demo. The endpoint does not exist unless this is set.
    demo_reset_token: str | None = None
    purge_accounts_after_days: int = 30
    # Allows extra browser origins by pattern, for example Vercel preview deployments.
    cors_origin_regex: str | None = None
    refresh_grace_seconds: int = 10
    # "local" keeps files on disk. "db" keeps them in the database (needed on hosts with an ephemeral disk).
    storage_backend: str = "local"
    upload_dir: str = "./uploads"
    max_upload_mb: int = 5
    max_files_per_user: int = 20
    # Live job feed. Off by default so the demo works offline; see README before enabling.
    feed_enabled: bool = False
    feed_url: str = "https://www.arbeitnow.com/api/job-board-api"
    feed_refresh_hours: int = 12
    feed_max_jobs: int = 60
    jwt_secret: str = DEV_JWT_SECRET
    access_token_minutes: int = 30
    refresh_token_days: int = 14
    anthropic_api_key: str | None = None
    anthropic_model: str = "claude-sonnet-5-5"
    anthropic_base_url: str = "https://api.anthropic.com"
    disclosure_encryption_key: str | None = None
    cors_origins: str = (
        "http://localhost:5173,http://127.0.0.1:5173,"
        "http://localhost:4173,http://127.0.0.1:4173,http://localhost"
    )
    demo_email: str = "asha.verma@example.com"
    demo_password: str = "ApplyEase123!"
    test_reset_token: str | None = None
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    @field_validator("database_url", "database_url_direct", mode="before")
    @classmethod
    def _fix_database_url(cls, value):
        return normalize_database_url(value)

    @field_validator("storage_backend")
    @classmethod
    def _known_storage_backend(cls, value: str) -> str:
        if value not in ("local", "db"):
            raise ValueError("STORAGE_BACKEND must be 'local' or 'db'")
        return value

    @property
    def migration_url(self) -> str:
        return self.database_url_direct or self.database_url

    @model_validator(mode="after")
    def _production_requires_real_secrets(self) -> "Settings":
        if self.environment.lower() == "production":
            if self.jwt_secret == DEV_JWT_SECRET or len(self.jwt_secret) < 32:
                raise ValueError("JWT_SECRET must be a unique value of at least 32 characters in production")
            if not self.disclosure_encryption_key:
                raise ValueError("DISCLOSURE_ENCRYPTION_KEY is required in production")
            if self.test_reset_token:
                raise ValueError("TEST_RESET_TOKEN must not be set in production")
            if self.database_url.startswith("sqlite"):
                raise ValueError("DATABASE_URL must point at PostgreSQL in production (SQLite would be lost on redeploy)")
        return self

    @property
    def cors_list(self) -> list[str]:
        return [x.strip() for x in self.cors_origins.split(",") if x.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
