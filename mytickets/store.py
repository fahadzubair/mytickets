"""The customer database. Every read and write names the club it is for."""
import json
import re
import sqlite3
import threading
from collections import Counter

from . import checker as checkers
from . import feeds, profiles

CLUBS = {"harbour": "Harbour City FC", "kestrel": "Kestrel Park Stadium"}
STOP = re.compile(r"\b(stop|unsubscribe|remove me|opt out|do not contact|don't contact)\b", re.I)
SCHEMA = """
CREATE TABLE fans (id INTEGER PRIMARY KEY, club TEXT, email TEXT, record TEXT, stopped INTEGER DEFAULT 0, UNIQUE (club, email));
CREATE TABLE email_checks (email TEXT PRIMARY KEY, status TEXT);
CREATE TABLE replies (id INTEGER PRIMARY KEY, club TEXT, fan INTEGER REFERENCES fans, message TEXT);
CREATE TABLE lists (id INTEGER PRIMARY KEY, club TEXT, product TEXT, fans TEXT);
CREATE TABLE drafts (id INTEGER PRIMARY KEY, club TEXT, list INTEGER REFERENCES lists, kind TEXT, subject TEXT, body TEXT,
                     status TEXT DEFAULT 'waiting');
CREATE TABLE outbox (id INTEGER PRIMARY KEY, club TEXT, draft INTEGER REFERENCES drafts, email TEXT, subject TEXT, body TEXT,
                     UNIQUE (draft, email));
"""


def _pack(fan):
    return json.dumps({**vars(fan), "bought": sorted(fan.bought)})


def _unpack(record):
    data = json.loads(record)
    return feeds.Fan(**{**data, "bought": set(data["bought"])})


class Store:
    def __init__(self, folder=feeds.DATA, clubs=CLUBS, checker=None):
        self.checker = checker or checkers.choose(folder)
        self.clubs = clubs
        self.lock = threading.RLock()
        self.db = sqlite3.connect(":memory:", check_same_thread=False)
        self.db.executescript(SCHEMA)
        self.reports = {}
        for club in clubs:
            fans, self.reports[club] = feeds.load(folder / club)
            self.db.executemany("INSERT INTO fans (club, email, record) VALUES (?, ?, ?)",
                                [(club, f.email, _pack(f)) for f in fans])
            for email, message in feeds.load_replies(folder / club):
                self.add_reply(club, email, message)

    def _all(self, sql, *args):
        with self.lock:
            return self.db.execute(sql, args).fetchall()

    def _write(self, sql, *args):
        with self.lock, self.db:
            return self.db.execute(sql, args)

    def add_reply(self, club, email, message):
        row = self._all("SELECT id FROM fans WHERE club = ? AND email = ?", club, email)
        if not row:
            return
        self._write("INSERT INTO replies (club, fan, message) VALUES (?, ?, ?)", club, row[0][0], message)
        if STOP.search(message):  # A plain "stop" is obeyed here, without waiting for any agent.
            self.stop(club, row[0][0])

    def stop(self, club, fan_id) -> bool:
        return self._write("UPDATE fans SET stopped = 1 WHERE club = ? AND id = ?", club, fan_id).rowcount == 1

    def fans(self, club) -> dict[int, feeds.Fan]:
        return {i: _unpack(r) for i, r in self._all("SELECT id, record FROM fans WHERE club = ?", club)}

    def contactable(self, club) -> dict[int, feeds.Fan]:
        rows = self._all("SELECT id, record FROM fans WHERE club = ? AND stopped = 0", club)
        return {i: f for i, r in rows if (f := _unpack(r)).may_contact}

    def good_emails(self, emails) -> set[str]:
        """The addresses that passed the check. Each one is paid for once, so answers are kept."""
        new = [e for e in emails if not self._all("SELECT 1 FROM email_checks WHERE email = ?", e)]
        if new:
            answers = self.checker.check(new)
            with self.lock, self.db:  # "unknown" is not kept, so it is asked again next time.
                self.db.executemany("INSERT OR REPLACE INTO email_checks VALUES (?, ?)", [a for a in answers.items() if a[1] != "unknown"])
        return self.already_good(emails)

    def already_good(self, emails) -> set[str]:
        """Like good_emails, but never asks the service."""
        status = dict(self._all("SELECT email, status FROM email_checks"))
        return {e for e in emails if status.get(e) in checkers.GOOD}

    def replies(self, club):
        return self._all("SELECT fan, message FROM replies WHERE club = ? ORDER BY id", club)

    def overview(self, club):
        fans = self.fans(club).values()
        bought = Counter(p for f in fans for p in f.bought)
        return {"club": self.clubs[club], "fans": len(fans), "can_be_contacted": len(self.contactable(club)),
                "season_ticket_buyers": bought["season"], "premium_buyers": bought["premium"]}

    def save_list(self, club, product, fan_ids) -> int:
        return self._write("INSERT INTO lists (club, product, fans) VALUES (?, ?, ?)", club, product, json.dumps(fan_ids)).lastrowid

    def get_list(self, club, list_id):
        rows = self._all("SELECT product, fans FROM lists WHERE club = ? AND id = ?", club, list_id)
        return (rows[0][0], json.loads(rows[0][1])) if rows else None

    def save_draft(self, club, list_id, kind, subject, body) -> int:
        return self._write("INSERT INTO drafts (club, list, kind, subject, body) VALUES (?, ?, ?, ?, ?)",
                           club, list_id, kind, subject, body).lastrowid

    def _recipients(self, club, list_id, kind):
        """Who a draft would reach right now, and how many it can no longer reach."""
        everyone = self.fans(club)
        chosen = [i for i in self.get_list(club, list_id)[1] if kind == "everyone" or profiles.segment(everyone[i]) == kind]
        allowed = self.contactable(club)
        good = self.already_good([f.email for f in allowed.values()])
        people = [allowed[i] for i in chosen if i in allowed and allowed[i].email in good]
        return people, len(chosen) - len(people)

    def draft(self, club, draft_id):
        """A draft as staff see it, with today's recipients and a sample filled in."""
        rows = self._all("SELECT list, kind, subject, body, status FROM drafts WHERE club = ? AND id = ?", club, draft_id)
        if not rows:
            return None
        list_id, kind, subject, body, status = rows[0]
        people, left_out = self._recipients(club, list_id, kind)
        name = people[0].first_name if people else "there"
        return {"id": draft_id, "list": f"L{list_id}", "ticket": profiles.PRODUCTS[self.get_list(club, list_id)[0]],
                "kind": profiles.SEGMENTS.get(kind, "Everyone"), "subject": subject, "body": body.replace("{first_name}", name),
                "status": status, "recipients": len(people), "left_out": left_out}

    def drafts(self, club):
        return [self.draft(club, i) for i, in self._all("SELECT id FROM drafts WHERE club = ? ORDER BY id", club)]

    def send(self, club, draft_id) -> int | None:
        """Puts an approved draft in the outbox, one message per person. Returns None if it was not approved or already went.

        The recipients are worked out again here, so a stop that came in after approval still counts.
        """
        with self.lock, self.db:
            if not self.db.execute("UPDATE drafts SET status = 'sent' WHERE club = ? AND id = ? AND status = 'approved'",
                                   (club, draft_id)).rowcount:
                return None
            list_id, kind, subject, body = self._all("SELECT list, kind, subject, body FROM drafts WHERE id = ?", draft_id)[0]
            people, _ = self._recipients(club, list_id, kind)
            self.db.executemany("INSERT INTO outbox (club, draft, email, subject, body) VALUES (?, ?, ?, ?, ?)",
                                [(club, draft_id, f.email, subject, body.replace("{first_name}", f.first_name or "there")) for f in people])
            return len(people)

    def decide(self, club, draft_id, status) -> bool:
        """Only a draft that is still waiting can be decided, so two clicks can't both count."""
        return self._write("UPDATE drafts SET status = ? WHERE club = ? AND id = ? AND status = 'waiting'",
                           status, club, draft_id).rowcount == 1
