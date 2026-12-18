"""Bring the database schema up to date on startup."""
import logging
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import inspect, text

from .config import get_settings
from .db import Base, engine

logger = logging.getLogger("applyease.migrate")
BACKEND_DIR = Path(__file__).resolve().parents[1]


def alembic_config() -> Config:
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "migrations"))
    cfg.set_main_option("sqlalchemy.url", get_settings().migration_url.replace("%", "%%"))
    return cfg


def _add_missing_job_columns() -> None:
    """Databases created before migrations existed may lack columns added in later releases."""
    columns = {column["name"] for column in inspect(engine).get_columns("jobs")}
    postgres = engine.dialect.name == "postgresql"
    statements = []
    if "source_spans" not in columns:
        statements.append(
            "ALTER TABLE jobs ADD COLUMN source_spans JSONB NOT NULL DEFAULT '{}'::jsonb"
            if postgres
            else "ALTER TABLE jobs ADD COLUMN source_spans JSON NOT NULL DEFAULT '{}'"
        )
    if "owner_id" not in columns:
        statements.append("ALTER TABLE jobs ADD COLUMN owner_id INTEGER")
    if "apply_url" not in columns:
        statements.append("ALTER TABLE jobs ADD COLUMN apply_url VARCHAR(1000)")
    if statements:
        with engine.begin() as conn:
            for statement in statements:
                conn.execute(text(statement))


def run_migrations() -> None:
    tables = set(inspect(engine).get_table_names())
    cfg = alembic_config()
    if "alembic_version" not in tables and "users" in tables:
        # Created by an earlier release with create_all(): bring it to the current shape, then adopt it.
        logger.info("Adopting an existing database into migrations")
        if "jobs" in tables:
            _add_missing_job_columns()
        Base.metadata.create_all(bind=engine)
        command.stamp(cfg, "head")
        return
    command.upgrade(cfg, "head")
