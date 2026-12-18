"""Runs the real migrations against a fresh SQLite file and compares the result with the models."""
import os
import tempfile
from pathlib import Path

import pytest

pytest.importorskip("alembic")


def test_upgrade_head_creates_every_model_table():
    db_file = Path(tempfile.mkdtemp(prefix="applyease-mig-"), "mig.db")
    os.environ["DATABASE_URL"] = f"sqlite:///{db_file.as_posix()}"
    from alembic import command
    from sqlalchemy import create_engine, inspect

    from app.migrate import alembic_config
    from app.models import Base

    cfg = alembic_config()
    cfg.set_main_option("sqlalchemy.url", f"sqlite:///{db_file.as_posix()}")
    command.upgrade(cfg, "head")
    inspector = inspect(create_engine(f"sqlite:///{db_file.as_posix()}"))
    for table in Base.metadata.sorted_tables:
        assert inspector.has_table(table.name), table.name
        actual = {c["name"] for c in inspector.get_columns(table.name)}
        assert {c.name for c in table.columns} <= actual, f"{table.name} is missing columns"
    command.downgrade(cfg, "base")
    assert not inspect(create_engine(f"sqlite:///{db_file.as_posix()}")).has_table("users")
