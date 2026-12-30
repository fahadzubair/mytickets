import pytest
from fastapi.testclient import TestClient

from mytickets.app import create_app
from mytickets.brains import ScriptedBrain
from mytickets.store import Store


@pytest.fixture
def store():
    return Store()


@pytest.fixture
def client(store):
    def sign_in(club="harbour", brain=None):
        c = TestClient(create_app(store, brain or ScriptedBrain()))
        assert c.post("/api/login", json={"club": club, "password": "demo-only"}).status_code == 200
        return c
    return sign_in
