import json

import pytest

from mytickets.tools import Toolbox, ToolError, reply_kind


@pytest.fixture
def box(store):
    return Toolbox(store, "harbour")


def test_leads_may_be_contacted_and_do_not_have_the_ticket(store, box):
    for product in ("season", "premium"):
        _, chosen = store.get_list("harbour", int(box.find_leads(product, 50)["list"][1:]))
        fans = store.fans("harbour")
        assert len(set(chosen)) == 50
        assert all(fans[i].may_contact and product not in fans[i].bought for i in chosen)


def test_agents_never_see_a_name_or_an_email(store, box):
    fans = store.fans("harbour")
    store.add_reply("harbour", fans[1].email, "Write to me at private.person@example.com or +44 7700 900123")
    leads = box.find_leads("premium", 50)
    seen = json.dumps([leads, box.read_replies(), box.buyer_profile("premium"), box.club_overview(),
                       box.read_list(leads["list"]), box.list_drafts(),
                       box.draft_message(leads["list"], "everyone", "Hello", "Hi {first_name}")])
    assert "@" not in seen and "900123" not in seen
    assert not any(f'"{f.first_name}"' in seen or f"{f.first_name} {f.last_name}" in seen for f in fans.values())
    assert "@example.com" in json.dumps(box.cards)  # Staff still see who they are.


def test_stop_is_obeyed_at_once_even_for_a_saved_list(store, box):
    list_id = box.find_leads("premium", 10)["list"]
    draft = box.draft_message(list_id, "everyone", "Hello", "Hi {first_name}")
    first = store.get_list("harbour", int(list_id[1:]))[1][0]
    store.add_reply("harbour", store.fans("harbour")[first].email, "please STOP")
    now = store.draft("harbour", int(draft["draft"][1:]))
    assert (now["recipients"], now["left_out"]) == (9, 1)
    assert first not in store.get_list("harbour", int(box.find_leads("premium", 50)["list"][1:]))[1]


def test_too_few_buyers_gives_no_list(store):
    small = Toolbox(store, "kestrel")
    assert small.buyer_profile("premium")["ready"] is False
    with pytest.raises(ToolError, match="any list would be a guess"):
        small.find_leads("premium", 5)


def test_one_club_cannot_use_another_clubs_list_fan_or_draft(store, box):
    other = Toolbox(store, "kestrel")
    list_id = box.find_leads("premium", 5)["list"]
    draft = int(box.draft_message(list_id, "everyone", "Hello", "Hi")["draft"][1:])
    fan = store.get_list("harbour", int(list_id[1:]))[1][0]
    with pytest.raises(ToolError):
        other.draft_message(list_id, "everyone", "Hello", "Hi")
    with pytest.raises(ToolError):
        other.send_draft(f"D{draft}")
    with pytest.raises(ToolError):
        other.do_not_contact(f"F{fan}")
    assert store.draft("kestrel", draft) is None and not store.decide("kestrel", draft, "approved")
    assert fan in store.contactable("harbour")


@pytest.mark.parametrize("name, given", [
    ("find_leads", {"product": "premium", "count": 51}),
    ("find_leads", {"product": "premium", "count": 0}),
    ("find_leads", {"product": "premium", "count": True}),
    ("find_leads", {"product": "parking", "count": 5}),
    ("find_leads", {"product": "premium", "count": 5, "club": "kestrel"}),
    ("do_not_contact", {"person": "F1 OR 1=1"}),
    ("draft_message", {"list": "L999", "kind": "everyone", "subject": "Hi", "body": "Hi"}),
    ("find_leads", {"product": "hospitality", "count": 5}),
    ("find_companies", {"count": 11}),
    ("research_companies", {"list": "L999"}),
    ("run", {}),
    ("__init__", {}),
])
def test_bad_requests_are_refused(box, name, given):
    with pytest.raises(ToolError):
        box.run(name, given)


@pytest.mark.parametrize("subject, body", [("", "Hi"), ("Hi\nBcc: x", "Hi"), ("Hi", "Hi {email}"), ("Hi", "x" * 901), ("Hi {first_name}", "Hi")])
def test_bad_drafts_are_refused(box, subject, body):
    list_id = box.find_leads("premium", 5)["list"]
    with pytest.raises(ToolError):
        box.draft_message(list_id, "everyone", subject, body)


def test_an_offer_in_a_draft_is_flagged(box):
    list_id = box.find_leads("premium", 5)["list"]
    assert box.draft_message(list_id, "everyone", "Hi", "Get 20% off")["warning"]
    assert not box.draft_message(list_id, "everyone", "Hi", "Come along")["warning"]


@pytest.mark.parametrize("message, kind", [
    ("Unsubscribe", "stop"), ("Yes, but please stop emailing", "stop"), ("Too expensive", "price"),
    ("I'm interested", "interested"), ("Is there parking?", "question"), ("Thanks", "other"),
])
def test_replies_are_sorted(message, kind):
    assert reply_kind(message) == kind


def test_a_stop_after_approval_still_counts(store, box):
    list_id = box.find_leads("premium", 10)["list"]
    draft = box.draft_message(list_id, "everyone", "Hello", "Hi {first_name}")["draft"]
    store.decide("harbour", int(draft[1:]), "approved")
    first = store.fans("harbour")[store.get_list("harbour", int(list_id[1:]))[1][0]].email
    store.add_reply("harbour", first, "stop")
    assert box.send_draft(draft) == {"draft": draft, "sent": 9, "left_out": 1}
    assert first not in [e for e, in store._all("SELECT email FROM outbox")]


@pytest.mark.parametrize("decision", [None, "rejected"])
def test_a_draft_nobody_approved_is_not_sent(store, box, decision):
    draft = box.draft_message(box.find_leads("premium", 5)["list"], "everyone", "Hello", "Hi")["draft"]
    if decision:
        store.decide("harbour", int(draft[1:]), decision)
    with pytest.raises(ToolError, match="Only a draft approved"):
        box.send_draft(draft)
    assert store._all("SELECT * FROM outbox") == []


def test_each_kind_gets_its_own_message(store, box):
    list_id = box.find_leads("premium", 50)["list"]
    kinds = box.read_list(list_id)["kinds"]
    assert sum(k["fans"] for k in kinds.values()) == 50 and len(kinds) > 1
    for kind, group in kinds.items():
        assert box.draft_message(list_id, kind, "Hello", "Hi")["recipients"] == group["fans"]
    empty = box.find_leads("premium", 1)["list"]
    missing = next(k for k in kinds if k not in box.read_list(empty)["kinds"])
    with pytest.raises(ToolError, match="Nobody on list"):
        box.draft_message(empty, missing, "Hello", "Hi")


def test_agents_cannot_use_the_screen_functions(store, box):
    list_id = int(box.find_leads("premium", 3)["list"][1:])
    for name, given in [("show_list", {"list_id": list_id}), ("show_replies", {}), ("answer_reply", {"reply_id": 1})]:
        with pytest.raises(ToolError):
            box.run(name, given)
    reply = next(r for r in box.show_replies() if r["can_answer"] and r["kind"] != "stop")
    try:
        box.answer_reply(reply["id"])
    except ToolError:
        pass
    assert reply["name"] not in json.dumps(box.list_drafts())
