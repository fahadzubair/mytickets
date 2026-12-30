"""What the agents are allowed to do.

The club is fixed when the toolbox is made, from the signed-in user. It is not
something an agent can choose, so no wording in a chat can reach another club.

Agents see fans as numbers such as F12, never as names. For companies they see the
name and job title of people the company names on its own website. They never see an
email address or a phone number of anyone.
"""
import re
from collections import Counter

from . import business, profiles
from .checker import CheckerDown
from .store import Store

MAX_LEADS = 50
MAX_COMPANIES = 10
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


ANSWERS = {  # A starting point for staff to edit. It promises nothing.
    "interested": "Great to hear from you. When is a good time for a short call? I will bring the options that suit you.",
    "price": "Thank you for being open about the price. Tell me how many of you are coming and I will look for something smaller that fits.",
    "question": "Thank you for asking. I am checking this for you and will come back with a clear answer.",
    "other": "Thank you for your message. Is there anything I can help you with before the next game?",
}


def _schema(name, description, **fields):
    return {"name": name, "description": description, "strict": True,
            "input_schema": {"type": "object", "properties": fields, "required": list(fields), "additionalProperties": False}}


PRODUCT = {"type": "string", "enum": list(profiles.PRODUCTS), "description": "The kind of ticket"}
LIST = {"type": "string", "description": "The list number, such as L3"}
SCHEMAS = {s["name"]: s for s in [
    _schema("club_overview", "Counts of fans, buyers, and fans who may be contacted."),
    _schema("buyer_profile", "The Ideal Customer Profile for a ticket: the signals its buyers share, and how well picks based "
            "on it did on fans it had not seen.", product={**PRODUCT, "enum": list(profiles.NAMES)}),
    _schema("find_leads", "Finds the fans who best match the buyers of a ticket, have not bought it, may be contacted, "
            "and have a working email address. Saves them as a list and returns its number, such as L3.",
            product=PRODUCT, count={"type": "integer", "description": f"How many fans, from 1 to {MAX_LEADS}"}),
    _schema("read_replies", "What fans wrote back to earlier messages, sorted into kinds."),
    _schema("do_not_contact", "Stops all messages to a person. Use it when a reply asks for that in any wording.",
            person={"type": "string", "description": "The number of the fan or decision maker, such as F12 or P12"}),
    _schema("read_list", "The kinds of fans on a list, how many of each, and the signals each kind shares most.", list=LIST),
    _schema("draft_message", "Saves a message to one kind of fan on a list, for club staff to approve. It is not sent.",
            list=LIST, kind={"type": "string", "enum": [*profiles.SEGMENTS, "everyone"], "description": "Who on the list it is for"},
            subject={"type": "string", "description": "At most 80 characters"},
            body={"type": "string", "description": "At most 900 characters. Write {first_name} where the fan's name goes."}),
    _schema("find_companies", "Finds the companies that best match the ones who rented a hospitality box before. Saves them as a list.",
            count={"type": "integer", "description": f"How many companies, from 1 to {MAX_COMPANIES}"}),
    _schema("research_companies", "Searches the web for every company on a list, and finds which of its decision makers still work there "
            "and can be written to.", list=LIST),
    _schema("read_research", "What the web search found about the companies on a list, and who can be written to.", list=LIST),
    _schema("draft_company_email", "Saves a personal email to one decision maker, for club staff to approve. It is not sent.",
            person={"type": "string", "description": "The person's number, such as P12"},
            quote={"type": "string", "description": "The exact words from the company's page that the email is built on"},
            subject={"type": "string", "description": "At most 80 characters"},
            body={"type": "string", "description": "At most 900 characters. Write {first_name} where their name goes."}),
    _schema("list_drafts", "Every draft, and whether it is waiting, approved, rejected or sent."),
    _schema("send_draft", "Sends a draft that club staff have approved. Any other draft is refused.",
            draft={"type": "string", "description": "The draft number, such as D3"}),
]}


def _ref(value, letter):
    if not re.fullmatch(rf"{letter}\d{{1,9}}", str(value)):
        raise ToolError(f"'{value}' is not a valid number. It should look like {letter}12.")
    return int(value[1:])


def offer_warning(subject, body):
    return "It mentions a price or an offer. Check it is real." if OFFER.search(subject + body) else ""


def check_words(subject, body):
    if not 1 <= len(subject.strip()) <= 80 or "\n" in subject:
        raise ToolError("The subject must be one line of 1 to 80 characters.")
    if not 1 <= len(body.strip()) <= 900:
        raise ToolError("The body must be 1 to 900 characters.")
    if re.search(r"[{}]", subject + body.replace("{first_name}", "")):
        raise ToolError("Only {first_name} can be filled in, and only in the body.")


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
        if product not in profiles.NAMES:
            raise ToolError(f"Unknown ticket '{product}'. Choose from: {', '.join(profiles.NAMES)}")
        fans = self.store.companies(self.club) if product == profiles.COMPANY_PRODUCT else self.store.fans(self.club)
        profile = profiles.build(fans.values(), product)
        return fans, profile

    def _ready_profile(self, product):
        profile = self._profile(product)[1]
        if not profile.ready:
            raise ToolError(f"Only {profile.buyers} bought this before. At least {profiles.MIN_BUYERS} are needed, "
                            "so any list would be a guess. Tell the user that.")
        return profile

    def club_overview(self):
        return self.store.overview(self.club)

    def buyer_profile(self, product):
        fans, profile = self._profile(product)
        if not profile.ready:
            return {"ticket": profiles.NAMES[product], "buyers": profile.buyers, "ready": False,
                    "why": f"Only {profile.buyers} buyers. At least {profiles.MIN_BUYERS} are needed for a fair profile."}
        result = {"ticket": profiles.NAMES[product], "buyers": profile.buyers, "ready": True,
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
        if product not in profiles.PRODUCTS:
            raise ToolError("find_leads is for fans. Use season or premium.")
        profile = self._ready_profile(product)
        open_to = {i: f for i, f in self.store.contactable(self.club).items() if product not in f.bought}
        ranked = sorted(open_to, key=lambda i: (-profile.score(open_to[i]), i))
        best, bad = self._with_good_emails(ranked, open_to, count)
        if not best:
            raise ToolError("Nobody is left to contact for this ticket.")
        list_id = self.store.save_list(self.club, product, best)
        self.cards.append({**self.show_list(list_id), "bad_emails": bad})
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

    def do_not_contact(self, person):
        company = str(person).startswith("P")
        stop = self.store.stop_contact if company else self.store.stop
        if not stop(self.club, _ref(person, "P" if company else "F")):
            raise ToolError(f"There is no {person}")
        return {"person": person, "contact": "stopped"}

    def _list(self, ref, companies=False):
        list_id = _ref(ref, "L")
        found = self.store.get_list(self.club, list_id)
        if not found:
            raise ToolError(f"There is no list {ref}. Make one first.")
        if (found[0] == profiles.COMPANY_PRODUCT) != companies:
            raise ToolError(f"{ref} is a list of {'fans' if companies else 'companies'}. Use the tools for that kind of list.")
        return list_id, *found

    def read_list(self, list):
        _, product, chosen = self._list(list)
        fans, kinds = self.store.fans(self.club), {}
        for i in chosen:
            kinds.setdefault(profiles.segment(fans[i]), []).append(fans[i])
        return {"ticket": profiles.PRODUCTS[product], "kinds": {
            kind: {"fans": len(group), "signals": [s for s, _ in Counter(t for f in group for t in profiles.traits(f)).most_common(5)]}
            for kind, group in kinds.items()}}

    def draft_message(self, list, kind, subject, body):
        list_id, _, chosen = self._list(list)
        fans = self.store.fans(self.club)
        if kind != "everyone" and not any(profiles.segment(fans[i]) == kind for i in chosen):
            raise ToolError(f"Nobody on list {list} is of the kind '{kind}'. Use read_list to see who is.")
        check_words(subject, body)
        return self._drafted(self.store.save_draft(self.club, list_id, kind, subject.strip(), body.strip()))

    def _drafted(self, draft_id):
        draft = self.store.draft(self.club, draft_id)
        warning = offer_warning(draft["subject"], draft["body"])
        self.cards.append({"type": "draft", **draft, "warning": warning})
        return {"draft": f"D{draft_id}", "status": "waiting for staff to approve", "recipients": draft["recipients"], "warning": warning}

    def list_drafts(self):
        return {"drafts": [{"draft": f"D{d['id']}", "status": d["status"], "to": d["to"], "recipients": d["recipients"]}
                           for d in self.store.drafts(self.club)]}

    def send_draft(self, draft):
        draft_id = _ref(draft, "D")
        now = self.store.draft(self.club, draft_id)
        if not now:
            raise ToolError(f"There is no draft {draft}")
        sent = self.store.send(self.club, draft_id)
        if sent is None:
            raise ToolError(f"Draft {draft} is {now['status']}. Only a draft approved on the screen can be sent, and only once.")
        self.cards.append({"type": "sent", "draft": f"D{draft_id}", "subject": now["subject"], "sent": sent, "left_out": now["left_out"]})
        return {"draft": draft, "sent": sent, "left_out": now["left_out"]}

    def find_companies(self, count):
        if type(count) is not int or not 1 <= count <= MAX_COMPANIES:
            raise ToolError(f"count must be a whole number from 1 to {MAX_COMPANIES}")
        profile = self._ready_profile(profiles.COMPANY_PRODUCT)
        open_to = {i: c for i, c in self.store.companies(self.club).items() if not c.bought}
        best = sorted(open_to, key=lambda i: (-profile.score(open_to[i]), i))[:count]
        list_id = self.store.save_list(self.club, profiles.COMPANY_PRODUCT, best)
        self.cards.append(self.show_list(list_id))
        return {"list": f"L{list_id}", "found": len(best), "chosen_from": len(open_to),
                "companies": [{"name": open_to[i].name, "why": profile.reasons(open_to[i])} for i in best]}

    def _reachable(self, company_id, pages):
        """Splits a company's contacts into those worth writing to and those who are not, with the reason."""
        yes, no = {}, []
        for i, person in self.store.contacts(self.club, company_id).items():
            reason = ("asked us to stop" if person["stopped"] else
                      "no longer on the company's website" if not business.still_there(person, pages) else
                      "email address failed the check" if not self.store.already_good([person["email"]]) else None)
            if reason:
                no.append({"name": person["name"], "title": person["title"], "why": reason})
            else:
                yes[i] = person
        return yes, no

    def research_companies(self, list):
        _, _, chosen = self._list(list, companies=True)
        companies, card = self.store.companies(self.club), []
        for i in chosen:
            pages = self.store.web.search(companies[i])
            present = [p["email"] for p in self.store.contacts(self.club, i).values() if business.still_there(p, pages)]
            try:
                self.store.good_emails(present)  # Nobody who has left is paid for.
            except CheckerDown:
                raise ToolError("The email check is not answering, so the research was stopped. Please try again later.") from None
            self.store.save_research(self.club, i, pages)
            card.append({"name": companies[i].name, **self._found(i, pages)})
        self.cards.append({"type": "research", "companies": card})
        return {"list": list, "researched": len(card), "decision_makers": sum(len(c["people"]) for c in card),
                "left_out": sum(len(c["left_out"]) for c in card)}

    def _found(self, company_id, pages):
        yes, no = self._reachable(company_id, pages)
        return {"pages": [{"title": p["title"], "url": p["url"]} for p in pages],
                "people": [{k: p[k] for k in ("name", "title", "email", "phone")} for p in yes.values()], "left_out": no}

    def read_research(self, list):
        _, _, chosen = self._list(list, companies=True)
        companies, found = self.store.companies(self.club), []
        for i in chosen:
            pages = self.store.research(self.club, i)
            if pages is None:
                raise ToolError(f"The companies on {list} have not been researched yet.")
            found.append({"company": companies[i].name, "signals": companies[i].signals,
                          "pages": [{**p, "text": CONTACT.sub("[hidden]", p["text"])} for p in pages],
                          "people": [{"person": f"P{n}", "title": p["title"]} for n, p in self._reachable(i, pages)[0].items()]})
        return {"companies": found}

    def draft_company_email(self, person, quote, subject, body):
        contact_id = _ref(person, "P")
        found = self.store.contact(self.club, contact_id)
        pages = self.store.research(self.club, found[0]) if found else None
        if not pages or contact_id not in self._reachable(found[0], pages)[0]:
            raise ToolError(f"{person} can't be written to. Use read_research to see who can.")
        url = business.quoted(quote, pages)
        if not url:
            raise ToolError("Those words are not on the company's pages. Copy a sentence exactly as it is written there.")
        check_words(subject, body)
        return self._drafted(self.store.save_company_draft(self.club, contact_id, quote.strip(), url, subject.strip(), body.strip()))

    # Below here is for the screens only. Agents can't call these, because they show names and email addresses.

    def show_list(self, list_id):
        product, chosen = self.store.get_list(self.club, list_id)
        everyone, profile = self._profile(product)
        card = {"list": f"L{list_id}", "ticket": profiles.NAMES[product]}
        if product == profiles.COMPANY_PRODUCT:
            return {"type": "companies", **card, "companies": [
                {"name": everyone[i].name, "site": everyone[i].email, "signals": everyone[i].signals, "why": profile.reasons(everyone[i]),
                 **({} if (pages := self.store.research(self.club, i)) is None else self._found(i, pages))} for i in chosen]}
        return {"type": "leads", **card, "fans": [
            {"fan": f"F{i}", "name": f"{everyone[i].first_name} {everyone[i].last_name}".strip(), "email": everyone[i].email,
             "phone": everyone[i].phone, "kind": profiles.SEGMENTS[profiles.segment(everyone[i])],
             "signals": profiles.signals(everyone[i]), "why": profile.reasons(everyone[i])} for i in chosen]}

    def show_replies(self):
        fans, open_to = self.store.fans(self.club), self.store.contactable(self.club)
        return [{"id": n, "name": f"{fans[i].first_name} {fans[i].last_name}".strip(), "fan_kind": profiles.SEGMENTS[profiles.segment(fans[i])],
                 "kind": reply_kind(m), "message": m, "can_answer": i in open_to} for n, i, m in self.store.inbox(self.club)]

    def answer_reply(self, reply_id):
        """Drafts an answer to one fan. Like every draft, it waits for a person."""
        found = next(((i, m) for n, i, m in self.store.inbox(self.club) if n == reply_id), None)
        if not found:
            raise ToolError("There is no such reply")
        fan = self.store.contactable(self.club).get(found[0])
        if not fan or reply_kind(found[1]) == "stop":
            raise ToolError("This fan has not agreed to be contacted, or asked us to stop.")
        try:
            good = self.store.good_emails([fan.email])
        except CheckerDown:
            raise ToolError("The email check is not answering. Please try again later.") from None
        if not good:
            raise ToolError("This fan's email address failed the check, so an answer would not arrive.")
        body = f"Hi {{first_name}},\n\n{ANSWERS[reply_kind(found[1])]}"
        return self.store.save_answer(self.club, found[0], found[1], "Thank you for your message", body)
