import random

import pytest

from standsense import feeds, profiles
from standsense.feeds import Fan


@pytest.fixture(scope="module")
def harbour():
    return feeds.load(feeds.DATA / "harbour")[0]


def test_it_finds_what_buyers_share():
    fans = [Fan(f"b{i}@example.com", company=True, party=4, bought={"premium"}) for i in range(40)]
    fans += [Fan(f"o{i}@example.com", company=False, party=4) for i in range(160)]
    profile = profiles.build(fans, "premium")
    assert [t.label for t in profile.top_traits()] == ["Buys through a company"]
    assert profile.score(fans[0]) > profile.score(fans[-1])


def test_missing_details_neither_help_nor_hurt(harbour):
    profile = profiles.build(harbour, "premium")
    assert profile.score(Fan("new@example.com")) == 0


def test_too_few_buyers_is_not_a_profile():
    fans = [Fan(f"{i}@example.com", games=9, bought={"season"} if i < 29 else set()) for i in range(200)]
    assert not profiles.build(fans, "season").ready
    assert profiles.check(fans, "season") is None


@pytest.mark.parametrize("product", profiles.PRODUCTS)
def test_picks_beat_random_on_fans_it_never_saw(harbour, product):
    assert profiles.check(harbour, product) > 2


def test_the_check_finds_nothing_when_there_is_nothing_to_find(harbour):
    """Buyers chosen by coin flip: a check that still reports a win would be broken."""
    r = random.Random(5)
    lifts = []
    for _ in range(10):
        fans = [Fan(f.email, games=f.games, party=f.party, km=f.km, food=f.food, company=f.company,
                    bought={"premium"} if r.random() < 0.2 else set()) for f in harbour]
        lifts.append(profiles.check(fans, "premium"))
    assert 0.8 < sum(lifts) / len(lifts) < 1.2
