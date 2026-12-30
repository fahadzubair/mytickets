import httpx
import pytest

from mytickets import checker
from mytickets.checker import CheckerDown, ZeroBounce
from mytickets.store import Store
from mytickets.tools import Toolbox, ToolError


def service(handler):
    return ZeroBounce("secret-key", httpx.Client(transport=httpx.MockTransport(handler)))


def test_zerobounce_answers_are_read():
    def handler(request):
        assert b"secret-key" in request.content
        return httpx.Response(200, json={"email_batch": [{"address": "Ada@example.com", "status": "valid"}, {"address": "ben@example.com", "status": "invalid"}]})
    assert service(handler).check(["ada@example.com", "ben@example.com", "cleo@example.com"]) == {
        "ada@example.com": "valid", "ben@example.com": "invalid", "cleo@example.com": "unknown"}


def test_big_lists_go_in_batches():
    sizes = []
    def handler(request):
        sizes.append(request.content.count(b"email_address"))
        return httpx.Response(200, json={"email_batch": []})
    service(handler).check([f"{i}@example.com" for i in range(450)])
    assert sizes == [200, 200, 50]


@pytest.mark.parametrize("reply", [httpx.Response(429), httpx.Response(200, text="oops"), httpx.Response(200, json={"error": "bad key"})])
def test_a_failed_check_is_never_a_pass(reply):
    with pytest.raises(CheckerDown) as e:
        service(lambda _: reply).check(["ada@example.com"])
    assert "secret-key" not in str(e.value)


class Counts:
    def __init__(self, bad=(), down=False):
        self.bad, self.down, self.asked = set(bad), down, []

    def check(self, emails):
        if self.down:
            raise CheckerDown("test")
        self.asked += emails
        return {e: "invalid" if e in self.bad else "valid" for e in emails}


def test_bad_addresses_are_replaced_by_the_next_best_fan():
    fine = Store(checker=Counts())
    first = [f["email"] for f in _leads(fine)]
    bad = first[:3]
    again = Store(checker=Counts(bad))
    result = Toolbox(again, "harbour").find_leads("premium", 10)
    emails = [f["email"] for f in _leads(again)]
    assert result["found"] == 10 and result["bad_emails_removed"] == 3
    assert not set(bad) & set(emails) and emails[:7] == first[3:]


def _leads(store):
    box = Toolbox(store, "harbour")
    box.find_leads("premium", 10)
    return box.cards[0]["fans"]


def test_only_likely_leads_are_checked_and_only_once():
    counts = Counts()
    store = Store(checker=counts)
    _leads(store)
    paid = len(counts.asked)
    _leads(store)
    assert paid == len(counts.asked) < 50


def test_no_list_is_made_while_the_checker_is_down():
    store = Store(checker=Counts(down=True))
    with pytest.raises(ToolError, match="email check"):
        Toolbox(store, "harbour").find_leads("premium", 5)
    assert store.get_list("harbour", 1) is None


def test_zerobounce_is_used_only_when_asked_for(monkeypatch, tmp_path):
    monkeypatch.delenv("ZEROBOUNCE_API_KEY", raising=False)
    assert isinstance(checker.choose(tmp_path), checker.SavedResults)
    monkeypatch.setenv("ZEROBOUNCE_API_KEY", "k")
    assert isinstance(checker.choose(tmp_path), ZeroBounce)


def test_an_unknown_answer_is_held_back_and_asked_again():
    counts = Counts()
    store = Store(checker=counts)
    counts.check = lambda emails: counts.asked.extend(emails) or {e: "unknown" for e in emails}
    assert store.good_emails(["ada@example.com"]) == set() == store.good_emails(["ada@example.com"])
    assert len(counts.asked) == 2
