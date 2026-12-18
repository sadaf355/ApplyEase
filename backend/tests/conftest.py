"""Backend tests run against a throwaway SQLite database; no services required."""
import os
import sys
import tempfile
from pathlib import Path

_tmp = tempfile.mkdtemp(prefix="applyease-test-")
os.environ["DATABASE_URL"] = f"sqlite:///{Path(_tmp, 'test.db').as_posix()}"
os.environ["JWT_SECRET"] = "test-secret-test-secret-test-secret-123"
os.environ["TEST_RESET_TOKEN"] = "test-reset"
os.environ["DEMO_RESET_TOKEN"] = "test-admin"
# Tests register many accounts and upload often from one address; the limits have their own tests.
os.environ["REGISTER_PER_HOUR"] = "1000"
os.environ["UPLOAD_PER_HOUR"] = "1000"
os.environ["IMPORT_PER_HOUR"] = "1000"
os.environ["UPLOAD_DIR"] = str(Path(_tmp, "uploads"))
os.environ.pop("ANTHROPIC_API_KEY", None)
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402


@pytest.fixture(scope="session")
def client():
    with TestClient(app) as c:  # runs lifespan: creates tables and seeds demo data
        yield c


@pytest.fixture()
def auth(client):
    client.post("/__test__/reset", headers={"X-Test-Reset-Token": "test-reset"})
    r = client.post("/auth/login", json={"email": "asha.verma@example.com", "password": "ApplyEase123!"})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


GOOD_ANSWERS = {
    "name": "Asha Verma",
    "email": "asha.verma@example.com",
    "phone": "98765 43210",
    "resume": "Asha_Verma_Resume.pdf",
    "resume__file": "demo-resume",  # the demo candidate's real, seeded resume file
    "authorization": "Yes",
    "why": "I enjoy turning messy data into clear reports that teams can act on.",
}
