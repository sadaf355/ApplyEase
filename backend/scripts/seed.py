import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.db import Base, SessionLocal, engine  # noqa: E402
from app.seed import seed  # noqa: E402

Base.metadata.create_all(bind=engine)
with SessionLocal() as db:
    seed(db)
print("Seeded demo candidate and demo jobs.")
