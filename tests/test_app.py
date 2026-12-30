import pytest
from fastapi.testclient import TestClient

from standsense.agents import BrainError
from standsense.app import create_app
from standsense.brains import ScriptedBrain


def ask(client, message):
    return client.post("/api/chat", json={"message": message})


def test_nothing_works_without_signing_in(store):
    c = TestClient(create_app(store, ScriptedBrain()))
    assert c.get("/api/dashboard").status_code == 401
    assert ask(c, "hi").status_code == 401
    assert c.post("/api/drafts/1", json={"decision": "approved"}).status_code == 401
    assert c.post("/api/login", json={"club": "harbour", "password": "wrong"}).status_code == 401


def test_each_club_sees_only_itself(client):
    assert client("harbour").get("/api/dashboard").json()["overview"]["club"] == "Harbour City FC"
    small = client("kestrel").get("/api/dashboard").json()
    assert small["overview"]["fans"] == 260 and small["profiles"][1]["ready"] is False


def test_a_draft_is_decided_once_and_by_its_own_club(client):
    harbour, kestrel = client("harbour"), client("kestrel")
    draft = ask(harbour, "Find 5 fans for premium tickets and write a message").json()["cards"][-1]
    url = f"/api/drafts/{draft['id']}"
    assert draft["status"] == "waiting"
    assert kestrel.post(url, json={"decision": "approved"}).status_code == 404
    assert harbour.post(url, json={"decision": "sent"}).status_code == 422
    assert harbour.post(url, json={"decision": "approved"}).json()["status"] == "approved"
    assert harbour.post(url, json={"decision": "rejected"}).status_code == 409


def test_the_chat_remembers_and_logout_forgets(client):
    c = client()
    ask(c, "Find 6 fans for premium tickets")
    assert "6 fans" in ask(c, "Write to them").json()["answer"]
    c.post("/api/logout")
    assert c.get("/api/dashboard").status_code == 401


@pytest.mark.parametrize("message", ["", "   ", "x" * 501])
def test_empty_and_huge_questions_are_refused(client, message):
    assert ask(client(), message).status_code == 422


def test_a_broken_assistant_gives_a_calm_message(client):
    class Broken:
        def step(self, *_):
            raise BrainError("secret detail")
    reply = ask(client(brain=Broken()), "hi")
    assert reply.status_code == 503 and "secret" not in reply.text
