"""Checks that an email address is real before anyone writes to it.

Bought lists are full of dead addresses. Writing to them wastes the message, and
enough bounces make email companies treat the club as a spammer.

ZeroBounce     asks the ZeroBounce service. Needs an account and costs money per address.
SavedResults   reads answers saved with the sample data. Free, and used by the tests.
"""
import csv
import os

import httpx

GOOD = {"valid", "catch-all"}  # catch-all: the company accepts every address, so no service can tell for sure
BATCH = 200
URL = "https://api.zerobounce.net/v2/validatebatch"


class CheckerDown(Exception):
    """No answer. The address is treated as not checked, never as good."""


class SavedResults:
    def __init__(self, folder):
        self.known = {}
        for path in sorted(folder.glob("*/*email_checks.csv")):
            with path.open(newline="", encoding="utf-8") as f:
                self.known.update({r["email"]: r["status"] for r in csv.DictReader(f)})

    def check(self, emails):
        return {e: self.known.get(e, "unknown") for e in emails}


class ZeroBounce:
    def __init__(self, key, client=None):
        self.key, self.client = key, client or httpx.Client(timeout=120)

    def check(self, emails):
        found = {}
        for i in range(0, len(emails), BATCH):
            batch = emails[i:i + BATCH]
            try:
                reply = self.client.post(URL, json={"api_key": self.key, "email_batch": [{"email_address": e} for e in batch]})
                reply.raise_for_status()
                found.update({r["address"].lower(): r["status"].lower() for r in reply.json()["email_batch"]})
            except (httpx.HTTPError, ValueError, KeyError, TypeError, AttributeError) as e:
                raise CheckerDown(type(e).__name__) from None  # The original error can hold the key or an address.
        return {e: found.get(e, "unknown") for e in emails}


def choose(folder):
    """ZeroBounce is opt-in, because it costs money and sends addresses to another company."""
    key = os.environ.get("ZEROBOUNCE_API_KEY")
    return ZeroBounce(key) if key else SavedResults(folder)
