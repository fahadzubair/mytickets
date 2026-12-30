"""What the agents are allowed to do.

The club is fixed when the toolbox is made, from the signed-in user. It is not
something an agent can choose, so no wording in a chat can reach another club.

Agents see fan numbers such as F12, never names or email addresses.
"""
import re
from collections import Counter

from . import profiles
from .checker import CheckerDown
from .store import Store

MAX_LEADS = 50
CONTACT = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+|\+?\d[\d\s().-]{7,}\d")
OFFER = re.compile(r"%|\$|£|€|\b(free|discount|half price|guarantee[ds]?)\b", re.I)
KINDS = [
    ("stop", re.compile(r"\b(stop|unsubscribe|remove me|opt out)\b", re.I)),
    ("price", re.compile(r"\b(expensive|price|cost|cheaper|afford)\b", re.I)),
    ("interested", re.compile(r"\b(interested|yes|book|call me|sounds great)\b", re.I)),
    ("question", re.compile(r"\?")),
]


class ToolError(Exception):
    """A mistake the agent can read and put right."""


def reply_kind(message):
    return next((kind for kind, pattern in KINDS if pattern.search(message)), "other")


def _schema(name, description, **fields):
    return {"name": name, "description": description, "strict": True,
            "input_schema": {"type": "object", "properties": fields, "required": list(fields), "additionalProperties": False}}


PRODUCT = {"type": "string", "enum": list(profiles.PRODUCTS), "description": "The kind of ticket"}
SCHEMAS = {s["name"]: s for s in [
    _schema("club_overview", "Counts of fans, buyers, and fans who may be contacted."),
    _schema("buyer_profile", "The Ideal Customer Profile for a ticket: the signals its buyers share, and how well picks based "
            "on it did on fans it had not seen.", product=PRODUCT),
    _schema("find_leads", "Finds the fans who best match the buyers of a ticket, have not bought it, may be contacted, "
            "and have a working email address. Saves them as a list and returns its number, such as L3.",
            product=PRODUCT, count={"type": "integer", "description": f"How many fans, from 1 to {MAX_LEADS}"}),
    _schema("read_replies", "What fans wrote back to earlier messages, sorted into kinds."),
    _schema("do_not_contact", "Stops all messages to a fan. Use it when a reply asks for that in any wording.",
            fan={"type": "string", "description": "The fan number, such as F12"}),
    _schema("draft_message", "Saves a message for club staff to approve. It is not sent.",
            list={"type": "string", "description": "The list number, such as L3"},
            subject={"type": "string", "description": "At most 80 characters"},
            body={"type": "string", "description": "At most 900 characters. Write {first_name} where the fan's name goes."}),
]}


def _ref(value, letter):
    if not re.fullmatch(rf"{letter}\d{{1,9}}", str(value)):
        raise ToolError(f"'{value}' is not a valid number. It should look like {letter}12.")
    return int(value[1:])


class Toolbox:
    def __init__(self, store: Store, club: str):
        self.store, self.club = store, club
        self.cards = []  # What the screen shows. Built here from the database, not from the agent's words.

    def run(self, name, given):
        if name not in SCHEMAS:
            raise ToolError(f"There is no tool called {name}")
        if set(given) != set(SCHEMAS[name]["input_schema"]["required"]):
            raise ToolError(f"{name} needs exactly: {', '.join(SCHEMAS[name]['input_schema']['required']) or 'nothing'}")
        return getattr(self, name)(**given)

    def _profile(self, product):
        if product not in profiles.PRODUCTS:
            raise ToolError(f"Unknown ticket '{product}'. Choose from: {', '.join(profiles.PRODUCTS)}")
        fans = self.store.fans(self.club)
        profile = profiles.build(fans.values(), product)
        return fans, profile

    def club_overview(self):
        return self.store.overview(self.club)

    def buyer_profile(self, product):
        fans, profile = self._profile(product)
        if not profile.ready:
            return {"ticket": profiles.PRODUCTS[product], "buyers": profile.buyers, "ready": False,
                    "why": f"Only {profile.buyers} buyers. At least {profiles.MIN_BUYERS} are needed for a fair profile."}
        result = {"ticket": profiles.PRODUCTS[product], "buyers": profile.buyers, "ready": True,
                  "better_than_random": round(profiles.check(fans.values(), product), 1),
                  "traits": [{"signal": t.label, "buyers_percent": round(t.buyers * 100), "others_percent": round(t.others * 100),
                              "times_more_common": round(t.times, 1)} for t in profile.top_traits()]}
        self.cards.append({"type": "profile", **result})
        return result

    def _with_good_emails(self, ranked, people, count):
        """Goes down the ranking until enough people have a working address. Nobody further down is checked."""
        best, bad = [], 0
        while ranked and len(best) < count:
            need = count - len(best)
            batch, ranked = ranked[:need], ranked[need:]
            try:
                good = self.store.good_emails([people[i].email for i in batch])
            except CheckerDown:
                raise ToolError("The email check is not answering, so no list was made. Please try again later.") from None
            passed = [i for i in batch if people[i].email in good]
            best, bad = best + passed, bad + len(batch) - len(passed)
        return best, bad

    def find_leads(self, product, count):
        if type(count) is not int or not 1 <= count <= MAX_LEADS:
            raise ToolError(f"count must be a whole number from 1 to {MAX_LEADS}")
        _, profile = self._profile(product)
        if not profile.ready:
            raise ToolError(f"Only {profile.buyers} people bought this ticket. At least {profiles.MIN_BUYERS} are needed, "
                            "so any list would be a guess. Tell the user that.")
        open_to = {i: f for i, f in self.store.contactable(self.club).items() if product not in f.bought}
        ranked = sorted(open_to, key=lambda i: (-profile.score(open_to[i]), i))
        best, bad = self._with_good_emails(ranked, open_to, count)
        if not best:
            raise ToolError("Nobody is left to contact for this ticket.")
        list_id = self.store.save_list(self.club, product, best)
        self.cards.append({"type": "leads", "list": f"L{list_id}", "ticket": profiles.PRODUCTS[product], "bad_emails": bad, "fans": [
            {"fan": f"F{i}", "name": f"{open_to[i].first_name} {open_to[i].last_name}".strip(), "email": open_to[i].email,
             "phone": open_to[i].phone, "kind": profiles.SEGMENTS[profiles.segment(open_to[i])],
             "signals": open_to[i].signals, "why": profile.reasons(open_to[i])} for i in best]})
        return {"list": f"L{list_id}", "found": len(best), "chosen_from": len(open_to), "bad_emails_removed": bad,
                "kinds": Counter(profiles.segment(open_to[i]) for i in best),
                "leads": [{"fan": f"F{i}", "why": profile.reasons(open_to[i])} for i in best[:10]]}

    def read_replies(self):
        rows = [{"fan": f"F{i}", "kind": reply_kind(m), "message": CONTACT.sub("[hidden]", m)} for i, m in self.store.replies(self.club)]
        counts = {}
        for r in rows:
            counts[r["kind"]] = counts.get(r["kind"], 0) + 1
        if rows:
            self.cards.append({"type": "replies", "counts": counts, "replies": rows})
        return {"counts": counts, "replies": rows}

    def do_not_contact(self, fan):
        if not self.store.stop(self.club, _ref(fan, "F")):
            raise ToolError(f"There is no fan {fan}")
        return {"fan": fan, "contact": "stopped"}

    def draft_message(self, list, subject, body):
        list_id = _ref(list, "L")
        if not self.store.get_list(self.club, list_id):
            raise ToolError(f"There is no list {list}. Use find_leads first.")
        if not 1 <= len(subject.strip()) <= 80 or "\n" in subject:
            raise ToolError("The subject must be one line of 1 to 80 characters.")
        if not 1 <= len(body.strip()) <= 900:
            raise ToolError("The body must be 1 to 900 characters.")
        if re.search(r"[{}]", subject + body.replace("{first_name}", "")):
            raise ToolError("Only {first_name} can be filled in, and only in the body.")
        draft_id = self.store.save_draft(self.club, list_id, subject.strip(), body.strip())
        draft = self.store.draft(self.club, draft_id)
        warning = "It mentions a price or an offer. Check it is real." if OFFER.search(subject + body) else ""
        self.cards.append({"type": "draft", **draft, "warning": warning})
        return {"draft": draft_id, "status": "waiting for staff to approve", "recipients": draft["recipients"], "warning": warning}
