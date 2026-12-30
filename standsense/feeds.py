"""Reads ticket files bought from different companies and merges them into one record per fan.

Each company names its columns differently and makes different mistakes.
A bad row is skipped and reported, never guessed at.
"""
import csv
import re
from dataclasses import dataclass, field
from pathlib import Path

DATA = Path(__file__).parent.parent / "data"
EMAIL = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")
KM_PER_MILE = 1.609344
TICKETS = {"single": "single", "season": "season", "premium": "premium"}


@dataclass
class Fan:
    email: str
    first_name: str = ""
    last_name: str = ""
    games: int | None = None
    party: int | None = None
    km: float | None = None
    food: float | None = None
    company: bool | None = None
    may_contact: bool = False
    said_no: bool = False
    booked_ahead: list[int] = field(default_factory=list)
    bought: set[str] = field(default_factory=set)
    spent: float = 0.0


@dataclass
class FileReport:
    file: str
    rows: int = 0
    repeats: int = 0
    problems: list[str] = field(default_factory=list)


def _email(raw):
    email = raw.strip().lower()
    if not EMAIL.fullmatch(email):
        raise ValueError("not a valid email address")
    return email


def _number(raw, kind=float):
    try:
        value = kind(raw.strip().lstrip("$").replace(",", ""))
    except ValueError:
        raise ValueError(f"'{raw}' is not a number") from None
    if not 0 <= value < 1_000_000:
        raise ValueError(f"'{raw}' is out of range")
    return value


def _read(path, handle):
    report = FileReport(path.name)
    with path.open(newline="", encoding="utf-8") as f:
        for line, row in enumerate(csv.DictReader(f), start=2):
            report.rows += 1
            try:
                if handle(row) is False:
                    report.repeats += 1
            except (ValueError, AttributeError) as e:
                report.problems.append(f"Row {line}: {e}")
            except KeyError as e:
                raise ValueError(f"{path.name} has no column {e}") from None
    return report


def load(folder: Path):
    """Returns the merged fans and one report per file."""
    fans: dict[str, Fan] = {}
    seen_attendance, seen_orders = set(), set()

    def fan(raw):
        email = _email(raw)
        return fans.setdefault(email, Fan(email))

    def attendance(row):
        email = _email(row["email"])
        games = _number(row["games_last_season"], int)
        party = _number(row["usual_party"], int)
        km = _number(row["distance_miles"]) * KM_PER_MILE
        if email in seen_attendance:
            return False
        seen_attendance.add(email)
        f = fan(email)
        f.games, f.party, f.km = games, party, km
        if not f.first_name:
            f.first_name, _, f.last_name = row["full_name"].strip().partition(" ")

    def sales(row):
        ticket = TICKETS.get(row["ticket_type"].strip().lower())
        if not ticket:
            raise ValueError(f"unknown ticket type '{row['ticket_type']}'")
        amount = _number(row["order_total"])
        days = _number(row["days_before_game"], int)
        email = _email(row["buyer_email"])
        if row["order_id"] in seen_orders:
            return False
        seen_orders.add(row["order_id"])
        f = fan(email)
        f.bought.add(ticket)
        f.spent += amount
        if ticket == "single":
            f.booked_ahead.append(days)

    def profiles(row):
        food = _number(row["food_spend_per_game"])
        f = fan(row["Email Address"])
        f.first_name, f.last_name = row["First"].strip(), row["Last"].strip()
        f.food = food
        f.company = row["company_invoice"].strip().upper() == "Y"
        # Only a clear yes counts, and one no beats any number of yeses.
        answer = row["marketing_ok"].strip().lower()
        f.said_no = f.said_no or answer == "no"
        f.may_contact = (f.may_contact or answer == "yes") and not f.said_no

    reports = [
        _read(folder / "attendance.csv", attendance),
        _read(folder / "sales.csv", sales),
        _read(folder / "profiles.csv", profiles),
    ]
    return list(fans.values()), reports


def load_replies(folder: Path):
    with (folder / "replies.csv").open(newline="", encoding="utf-8") as f:
        return [(_email(r["email"]), r["message"].strip()) for r in csv.DictReader(f)]
