from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import create_app

FIX = Path(__file__).parent / "fixtures"


@pytest.fixture
def sample():
    return (FIX / "sample_profile.md").read_bytes()


@pytest.fixture
def client(tmp_path):
    app = create_app(tmp_path)
    app.state.run_inline = True
    return TestClient(app, follow_redirects=False)


@pytest.fixture
def seeded(client, sample):
    r = client.post("/profile", files={"file": ("p.md", sample)})
    assert r.status_code == 303
    return client


def conn_of(client):
    return client.app.state.conn
