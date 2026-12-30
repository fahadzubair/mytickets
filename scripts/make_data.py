"""Makes the sample ticket files in data/. Every fan is invented.

The mistakes are deliberate: bought data is never clean, so neither is this.
"""
import csv
import random
from pathlib import Path

DATA = Path(__file__).parent.parent / "data"
FIRST = "Ada Ben Cleo Dario Elif Finn Greta Hugo Ines Jonas Kira Leo Mina Nico Orla Pavel Quinn Rosa Sami Tess Uma Viktor Wren Yara Zane".split()
LAST = "Abbot Birch Calder Dunmore Ellwood Farrow Garside Holt Ingram Jarrow Kestle Lorne Marsh Norwood Oakes Penrose Quill Rook Selby Thorne Usher Vance Wilder Yardley".split()

# Each kind of fan: share, miles, games, party, food spend, company %, days booked ahead, season %, premium %
KINDS = {
    "business": (0.10, (2, 40), (1, 9), (2, 6), (35, 90), 0.80, (14, 60), 0.05, 0.38),
    "loyal": (0.18, (1, 15), (7, 19), (1, 2), (8, 40), 0.05, (10, 50), 0.42, 0.06),
    "family": (0.27, (3, 30), (1, 6), (3, 6), (18, 55), 0.04, (15, 60), 0.09, 0.03),
    "casual": (0.45, (2, 90), (0, 4), (1, 3), (0, 30), 0.03, (0, 20), 0.02, 0.01),
}
# What a data company knows about each kind of fan: income, owns home, children, age, job, employer size, interest
INCOMES = ["Under $75k", "$75k to $150k", "Over $150k"]
AGES = ["18 to 34", "35 to 54", "55 or over"]
JOBS = ["Owner or director", "Manager", "Staff", "Not working"]
SIZES = ["Under 50 people", "50 to 500 people", "Over 500 people"]
INDUSTRIES = ["Finance", "Technology", "Construction", "Health", "Retail"]
INTERESTS = ["Dining out", "Travel", "Family days out", "Sport", "Music"]
SIGNALS = {
    "business": ((1, 3, 6), 0.8, 0.4, (2, 6, 2), (5, 4, 1, 0), (3, 5, 2), (4, 4, 3, 1, 1), (5, 4, 1, 2, 1)),
    "loyal": ((4, 4, 2), 0.6, 0.3, (3, 4, 3), (1, 3, 5, 2), (3, 3, 3), (1, 1, 2, 2, 2), (1, 1, 1, 8, 1)),
    "family": ((3, 5, 2), 0.7, 0.9, (2, 7, 1), (1, 3, 5, 1), (3, 3, 3), (1, 1, 1, 2, 2), (1, 2, 8, 2, 1)),
    "casual": ((5, 3, 1), 0.4, 0.3, (5, 3, 2), (1, 2, 6, 3), (3, 3, 3), (1, 1, 1, 1, 3), (2, 2, 1, 2, 4)),
}
REPLIES = [
    "Is there parking with the hospitality package?",
    "Sounds great, how do I book two premium seats?",
    "Too expensive for us this year, sorry.",
    "Please stop emailing me.",
    "What time do the doors open?",
    "I'm interested, can someone call me?",
    "Unsubscribe",
    "Can I bring clients and pay by invoice?",
    "The price is a bit high. Is there a smaller package?",
    "Yes please, send me the details.",
    "Can we sit together as a group of five?",
    "Remove me from your list, thanks.",
]


def write(path, header, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        out = csv.writer(f, lineterminator="\n")
        out.writerow(header)
        out.writerows(rows)


def make_club(club, fans, seed):
    r = random.Random(seed)
    attendance, sales, profiles, emails = [], [], [], []
    order = 1000
    signals, s = [], random.Random(seed + 1000)
    for n in range(fans):
        first, last = r.choice(FIRST), r.choice(LAST)
        email = f"{first}.{last}{n}@example.com".lower()
        emails.append(email)
        kind = r.choices(list(KINDS), [k[0] for k in KINDS.values()])[0]
        _, miles, games, party, food, company, ahead, season, premium = KINDS[kind]

        messy = r.choice([email, email, email.upper(), f" {email} "])
        attendance.append([messy, f"{first} {last}", r.randint(*games), r.randint(*party), round(r.uniform(*miles), 1)])

        def sell(product, low, high):
            nonlocal order
            order += 1
            sales.append([f"{club[:2].upper()}{order}", email, product, f"${r.randint(low, high):,}.00", r.randint(*ahead)])

        for _ in range(r.randint(0, 3)):
            sell("Single", 25, 80)
        if r.random() < season:
            sell("Season", 450, 900)
        if r.random() < premium:
            sell("Premium", 900, 3200)
        if r.random() < 0.9:
            consent = "yes" if r.random() < 0.72 else r.choice(["no", "no", ""])
            profiles.append([first, last, email, round(r.uniform(*food), 2), "Y" if r.random() < company else "N", consent])

        if s.random() < 0.85:
            income, owns, children, age, job, size, industry, interest = SIGNALS[kind]
            work = s.choices(JOBS, job)[0]
            employer = ["", ""] if work == "Not working" else [s.choices(SIZES, size)[0], s.choices(INDUSTRIES, industry)[0]]
            signals.append([email, f"({s.choice([312, 415, 602])}) 555-01{s.randrange(100):02}", s.choices(INCOMES, income)[0],
                            "Own" if s.random() < owns else "Rent", "Y" if s.random() < children else "N",
                            s.choices(AGES, age)[0], work, *employer, s.choices(INTERESTS, interest)[0]])

    # The kind of trouble real files bring
    signals += s.sample(signals, 7)
    signals.append([emails[2], "(312) 555-0100", "Lots", "Own", "N", AGES[0], JOBS[2], SIZES[0], INDUSTRIES[0], INTERESTS[0]])
    s.shuffle(signals)
    attendance += r.sample(attendance, 12)
    sales += r.sample(sales, 9)
    attendance.append(["not-an-email", "Unknown Fan", 3, 2, 10])
    attendance.append([emails[0], "Ada Abbot", "many", 2, 10])
    sales.append([f"{club[:2].upper()}9999", emails[1], "Parking", "$15.00", 2])
    r.shuffle(attendance)
    r.shuffle(sales)

    write(DATA / club / "attendance.csv", ["email", "full_name", "games_last_season", "usual_party", "distance_miles"], attendance)
    write(DATA / club / "sales.csv", ["order_id", "buyer_email", "ticket_type", "order_total", "days_before_game"], sales)
    write(DATA / club / "profiles.csv", ["First", "Last", "Email Address", "food_spend_per_game", "company_invoice", "marketing_ok"], profiles)
    write(DATA / club / "signals.csv", ["email", "phone", "household_income", "home", "children_at_home", "age_band", "job_level",
                                        "employer_size", "employer_industry", "top_interest"], signals)
    # Some addresses are dead, some are traps, and for some no service can say.
    checks = [[e, s.choices(["valid", "invalid", "catch-all", "spamtrap", "unknown"], [86, 9, 2, 1, 2])[0]] for e in emails]
    write(DATA / club / "email_checks.csv", ["email", "status"], checks)
    writers = r.sample(emails, len(REPLIES))
    write(DATA / club / "replies.csv", ["email", "message"], list(zip(writers, REPLIES)))


if __name__ == "__main__":
    make_club("harbour", 1500, 11)
    make_club("kestrel", 260, 29)
