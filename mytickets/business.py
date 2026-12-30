"""Business leads: companies that may rent a hospitality box, and who decides there.

The company data is bought, like the fan data. What is new about a company, and
who works there today, comes from its web pages.
"""
import csv
import json
from dataclasses import dataclass, field

from .feeds import KM_PER_MILE, FileReport, _email, _number, _read


@dataclass
class Company:
    email: str  # The website address. Named like Fan's key, so the same profile code works for both.
    name: str
    signals: dict[str, list[str]]
    bought: set[str] = field(default_factory=set)


def load(folder) -> tuple[list[Company], list[dict], list[FileReport]]:
    """Returns the companies, their contacts, and one report per file."""
    companies, contacts, seen = {}, [], set()

    def company(row):
        site = row["website"].strip().lower()
        km = _number(row["distance_miles"]) * KM_PER_MILE
        if site in companies:
            return False
        companies[site] = Company(site, row["company"].strip(), {
            "Company": [f"{row['employees']} employees", f"Revenue {row['revenue']}", row["industry"]],
            "Growth": ["Hiring in sales" if row["hiring_sales"] == "Y" else "Not hiring in sales"],
            "Location": ["Office within 25 km" if km < 25 else "Office over 25 km away"],
        }, {"hospitality"} if row["bought_hospitality"] == "Y" else set())

    def contact(row):
        email, site = _email(row["email"]), row["website"].strip().lower()
        if site not in companies:
            raise ValueError(f"unknown company '{site}'")
        if email in seen:
            return False
        seen.add(email)
        contacts.append({"company": site, "name": row["name"].strip(), "title": row["title"].strip(), "email": email, "phone": row["phone"].strip()})

    reports = [_read(folder / "companies.csv", company), _read(folder / "contacts.csv", contact)]
    return list(companies.values()), contacts, reports


class SavedPages:
    """Stands in for a web search. The sample companies are invented, so a real search would find nothing."""
    def __init__(self, folder):
        self.pages = {}
        for path in sorted(folder.glob("*/web_pages.json")):
            self.pages.update(json.loads(path.read_text(encoding="utf-8")))

    def search(self, company: Company) -> list[dict]:
        """The pages found about a company, each with a url, a title and its text."""
        return self.pages.get(company.email, [])


def flat(text):
    return " ".join(text.lower().split())


def still_there(contact, pages) -> bool:
    """People change jobs faster than bought lists do, so the company's own pages must still name them."""
    return any(flat(contact["name"]) in flat(p["text"]) for p in pages)


def quoted(quote, pages) -> str | None:
    """The address of the page that really says this, or None."""
    return next((p["url"] for p in pages if len(flat(quote)) >= 15 and flat(quote) in flat(p["text"])), None)
