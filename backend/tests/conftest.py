import os
import sys
import tempfile
from pathlib import Path

import pytest

_tmp = Path(tempfile.mkdtemp(prefix="pmo-test-"))
os.environ.update(PMO_DATABASE_URL=f"sqlite:///{_tmp / 'test.db'}", PMO_STORAGE_DIR=str(_tmp / "storage"),
                  PMO_LLM_ENABLED="off", PMO_SEED_DEMO="1", PMO_INTEGRATION_MODE="mock")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402


@pytest.fixture(scope="session")
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture(scope="session")
def login(client):
    cache = {}

    def _login(email):
        if email not in cache:
            r = client.post("/api/auth/login", json={"email": email, "password": "Demo@123"})
            assert r.status_code == 200, r.text
            cache[email] = {"Authorization": f"Bearer {r.json()['token']}"}
        return cache[email]
    return _login
