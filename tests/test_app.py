import pytest
from fastapi.testclient import TestClient

from mytickets.agents import BrainError
from mytickets.app import create_app
from mytickets.brains import ScriptedBrain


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


def first_draft(c):
    return next(x for x in ask(c, "Find 5 fans for premium tickets and write a message").json()["cards"] if x["type"] == "draft")


def test_a_waiting_draft_can_be_edited_but_an_approved_one_cannot(client):
    c = client()
    url = f"/api/drafts/{first_draft(c)['id']}"
    changed = c.put(url, json={"subject": " New subject ", "body": "Hi {first_name}, 20% off"}).json()
    assert changed["subject"] == "New subject" and "{" not in changed["body"] and "{first_name}" in changed["template"] and changed["warning"]
    assert c.put(url, json={"subject": "", "body": "Hi"}).status_code == 422
    assert c.put(url, json={"subject": "Hi", "body": "Hi {email}"}).status_code == 422
    c.post(url, json={"decision": "approved"})
    assert c.put(url, json={"subject": "Sneaky", "body": "Changed"}).status_code == 409
    assert next(d for d in c.get("/api/work").json()["drafts"] if d["id"] == changed["id"])["subject"] == "New subject"


def test_send_needs_approval_and_works_once(store, client):
    c = client()
    draft = first_draft(c)
    url = f"/api/drafts/{draft['id']}"
    assert c.post(url + "/send").status_code == 409
    c.post(url, json={"decision": "approved"})
    assert c.post(url + "/send").json()["sent"] == draft["recipients"]
    assert c.post(url + "/send").status_code == 409
    assert store._all("SELECT count(*) FROM outbox")[0][0] == draft["recipients"]


def test_a_club_cannot_touch_another_clubs_work(client):
    harbour, kestrel = client("harbour"), client("kestrel")
    url = f"/api/drafts/{first_draft(harbour)['id']}"
    reply = harbour.get("/api/work").json()["replies"][0]["id"]
    assert kestrel.put(url, json={"subject": "Hi", "body": "Hi"}).status_code == 404
    assert kestrel.post(url + "/send").status_code == 404
    assert kestrel.post(f"/api/replies/{reply}/answer").status_code == 409
    work = kestrel.get("/api/work").json()
    assert work["drafts"] == [] and work["lists"] == [] and reply not in [r["id"] for r in work["replies"]]


def test_one_fan_gets_one_answer(store, client):
    c = client()
    replies = c.get("/api/work").json()["replies"]
    assert len(replies) == 12 and all(not r["can_answer"] for r in replies if r["kind"] == "stop")
    codes = {}
    for r in replies:
        a = c.post(f"/api/replies/{r['id']}/answer")
        codes[r["id"]] = a.status_code
        if a.status_code == 200:
            assert a.json()["who"] == r["name"] and a.json()["quote"] == r["message"] and a.json()["recipients"] == 1
            assert c.post(f"/api/replies/{r['id']}/answer").json()["id"] == a.json()["id"]
        if not r["can_answer"]:
            assert a.status_code == 409
    assert 200 in codes.values()
    work = c.get("/api/work").json()
    assert len(work["drafts"]) == list(codes.values()).count(200) and all(d["status"] == "waiting" for d in work["drafts"])


def test_saved_lists_can_be_opened_again(client):
    c = client()
    cards = ask(c, "Find 3 fans for season tickets").json()["cards"] + ask(c, "Find 3 companies").json()["cards"]
    lists = c.get("/api/work").json()["lists"]
    assert [x["type"] for x in lists] == ["companies", "leads"]
    assert lists[1]["fans"] == cards[0]["fans"] and "people" in lists[0]["companies"][0]


@pytest.mark.parametrize("method, path", [("get", "/api/work"), ("put", "/api/drafts/1"), ("post", "/api/drafts/1/send"), ("post", "/api/replies/1/answer")])
def test_the_new_screens_need_a_sign_in(store, method, path):
    body = {"json": {"subject": "Hi", "body": "Hi"}} if method == "put" else {}
    assert getattr(TestClient(create_app(store, ScriptedBrain())), method)(path, **body).status_code == 401
