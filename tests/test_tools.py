import json

import pytest

from standsense.tools import Toolbox, ToolError, reply_kind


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
                       box.draft_message(leads["list"], "Hello", "Hi {first_name}")])
    assert "@" not in seen and "900123" not in seen
    assert not any(f'"{f.first_name}"' in seen or f"{f.first_name} {f.last_name}" in seen for f in fans.values())
    assert "@example.com" in json.dumps(box.cards)  # Staff still see who they are.


def test_stop_is_obeyed_at_once_even_for_a_saved_list(store, box):
    list_id = box.find_leads("premium", 10)["list"]
    draft = box.draft_message(list_id, "Hello", "Hi {first_name}")
    first = store.get_list("harbour", int(list_id[1:]))[1][0]
    store.add_reply("harbour", store.fans("harbour")[first].email, "please STOP")
    now = store.draft("harbour", draft["draft"])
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
    draft = box.draft_message(list_id, "Hello", "Hi")["draft"]
    fan = store.get_list("harbour", int(list_id[1:]))[1][0]
    with pytest.raises(ToolError):
        other.draft_message(list_id, "Hello", "Hi")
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
    ("do_not_contact", {"fan": "F1 OR 1=1"}),
    ("draft_message", {"list": "L999", "subject": "Hi", "body": "Hi"}),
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
        box.draft_message(list_id, subject, body)


def test_an_offer_in_a_draft_is_flagged(box):
    list_id = box.find_leads("premium", 5)["list"]
    assert box.draft_message(list_id, "Hi", "Get 20% off")["warning"]
    assert not box.draft_message(list_id, "Hi", "Come along")["warning"]


@pytest.mark.parametrize("message, kind", [
    ("Unsubscribe", "stop"), ("Yes, but please stop emailing", "stop"), ("Too expensive", "price"),
    ("I'm interested", "interested"), ("Is there parking?", "question"), ("Thanks", "other"),
])
def test_replies_are_sorted(message, kind):
    assert reply_kind(message) == kind
