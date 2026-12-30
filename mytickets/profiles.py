"""Builds the Ideal Customer Profile (ICP) for each kind of ticket.

It compares fans who bought a ticket with fans who did not, and learns which
signals the buyers share. The maths is simple on purpose, so every suggestion
can be explained to the person selling the ticket.

Gender, race, religion, health and credit scores are never used.
"""
import math
from dataclasses import dataclass

from .business import Company

PRODUCTS = {"season": "Season ticket", "premium": "Premium ticket"}
COMPANY_PRODUCT = "hospitality"
NAMES = {**PRODUCTS, COMPANY_PRODUCT: "Hospitality box"}  # The first two are for fans, the last for companies
MIN_BUYERS = 30
FOLDS = 5
SEGMENTS = {  # The first one that fits is used
    "business": "Business host",
    "family": "Family",
    "regular": "Regular",
    "casual": "Casual visitor",
}


def _band(value, *bands):
    if value is None:
        return None
    for limit, label in bands:
        if value < limit:
            return label


def segment(fan) -> str:
    """Which kind of fan this is, so each kind can get its own message."""
    if fan.company:
        return "business"
    if (fan.party or 0) >= 3 or ("Children at home" in fan.signals.get("Household", []) and (fan.party or 0) >= 2):
        return "family"
    return "regular" if (fan.games or 0) >= 8 else "casual"


def signals(fan) -> dict[str, list[str]]:
    """Everything known about a fan or a company that a profile may use, sorted into groups."""
    if isinstance(fan, Company):
        return fan.signals
    ahead = sum(fan.booked_ahead) / len(fan.booked_ahead) if fan.booked_ahead else None
    habits = [
        _band(fan.km, (15, "Lives within 15 km"), (60, "Lives 15 to 60 km away"), (math.inf, "Lives over 60 km away")),
        _band(fan.games, (3, "Came to 0 to 2 games"), (8, "Came to 3 to 7 games"), (math.inf, "Came to 8 or more games")),
        _band(fan.party, (2, "Comes alone"), (3, "Comes as a pair"), (math.inf, "Comes in a group of 3 or more")),
        _band(fan.food, (15, "Spends under $15 on food"), (40, "Spends $15 to $40 on food"), (math.inf, "Spends over $40 on food")),
        _band(ahead, (7, "Books in the last week"), (21, "Books 1 to 3 weeks ahead"), (math.inf, "Books over 3 weeks ahead")),
        None if fan.company is None else "Buys through a company" if fan.company else "Buys personally",
    ]
    return {"Habits": [h for h in habits if h], **fan.signals}


def traits(fan) -> list[str]:
    return [t for group in signals(fan).values() for t in group]


@dataclass
class Trait:
    label: str
    buyers: float  # share of buyers who have it
    others: float  # share of everyone else who has it

    @property
    def weight(self):
        return math.log(self.buyers / self.others)

    @property
    def times(self):
        return self.buyers / self.others


@dataclass
class Profile:
    product: str
    buyers: int
    fans: int
    traits: dict[str, Trait]

    @property
    def ready(self):
        """Too few buyers would give a confident answer built on luck."""
        return self.buyers >= MIN_BUYERS

    def score(self, fan) -> float:
        return sum(self.traits[t].weight for t in traits(fan) if t in self.traits)

    def reasons(self, fan, limit=3) -> list[str]:
        good = [self.traits[t] for t in traits(fan) if t in self.traits and self.traits[t].times >= 1.2]
        return [t.label for t in sorted(good, key=lambda t: -t.weight)[:limit]]

    def top_traits(self, limit=4) -> list[Trait]:
        return sorted((t for t in self.traits.values() if t.times >= 1.2), key=lambda t: -t.weight)[:limit]


def build(fans, product: str) -> Profile:
    buyers = [set(traits(f)) for f in fans if product in f.bought]
    others = [set(traits(f)) for f in fans if product not in f.bought]
    labels = sorted(set().union(*buyers, *others))

    def share(group, label):
        # The +1 and +2 stop one unusual fan from looking like a rule.
        return (sum(label in t for t in group) + 1) / (len(group) + 2)

    return Profile(product, len(buyers), len(fans), {l: Trait(l, share(buyers, l), share(others, l)) for l in labels})


def check(fans, product: str) -> float | None:
    """How many times more buyers are in the top 10% of picks than in a random 10%.

    Every fan is scored by a profile that never saw them, so it can't cheat.
    """
    if not build(fans, product).ready:
        return None
    ordered = sorted(fans, key=lambda f: f.email)
    picked = hits = 0
    for fold in range(FOLDS):
        hidden = ordered[fold::FOLDS]
        profile = build([f for i, f in enumerate(ordered) if i % FOLDS != fold], product)
        best = sorted(hidden, key=profile.score, reverse=True)[: max(1, len(hidden) // 10)]
        picked += len(best)
        hits += sum(product in f.bought for f in best)
    return (hits / picked) / (sum(product in f.bought for f in fans) / len(fans))
