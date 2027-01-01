# MyTickets

**Helps stadiums and clubs find the people most likely to buy, and write to them.**

[![Tests](https://github.com/fahadzubair/mytickets/actions/workflows/tests.yml/badge.svg)](https://github.com/fahadzubair/mytickets/actions/workflows/tests.yml)

![The assistant showing 15 likely buyers, with the reasons each one was picked](docs/screenshot.png)

## In 30 seconds

- **The problem:** clubs send everyone the same email, so their most expensive seats are hard to sell.
- **The product:** a chat assistant. A salesperson types *"Find 15 fans for premium tickets and write them a message"*, and gets a list of likely buyers, the reasons for each one, and messages ready to approve.
- **Who it's for:** the ticket sales team at a stadium or club. No technical skill needed.
- **How it's built:** five AI agents in Python, each with one job, working as a team.
- **What you're looking at:** a working demo with invented data, based on a ticketing product I built earlier, which clubs tried out.

*The first half of this page is the business side. The second half is [for engineers](#for-engineers).*

# The business side

## Why clubs need this

Premium seats and hospitality boxes earn a club the most money. The people who would buy them are already in the club's data, but nobody can see them. The data comes from different companies, in different formats, full of repeats and old email addresses.

So the sales team guesses. Fans get emails they don't care about, and real buyers are missed.

## How it works

```mermaid
flowchart LR
    A["Learn from<br/>past buyers"] --> B["Find similar<br/>people"]
    B --> C["Check<br/>emails"]
    C --> D["Write<br/>messages"]
    D --> E["A person<br/>approves"]
    E --> F["Send"]
    classDef work fill:#dbeafe,stroke:#2563eb,color:#0f172a
    class A,B,C,D work
    classDef check fill:#fef3c7,stroke:#d97706,color:#0f172a
    class E check
    classDef good fill:#dcfce7,stroke:#16a34a,color:#0f172a
    class F good
```

**1. Learn from past buyers.** MyTickets studies people who already bought and finds what they have in common. This is called an Ideal Customer Profile.

**2. Find more people like them.** Every lead comes with an email, a phone number and the signals behind the pick:

| Signal | What it tells the sales team |
|---|---|
| **Household** | Owns or rents a home, has children at home |
| **Financial** | Income band |
| **Demographics** | Age band, main interest |
| **Firmographics** | Job level, employer size, industry |
| **Habits** | Games attended, group size, food spend, how early they book |

**3. Say the right thing to each group.** A family and a business host want different things from a game. Fans are split into business hosts, families, regulars and casual visitors, and each group gets its own message.

**4. Sell to companies too.** Companies rent hospitality boxes for clients and staff. MyTickets reads up on each company, finds who decides there, and writes each of them a personal email:

![A personal email to a chief executive, built on news from the company's website](docs/email.png)

## What the sales team sees

| Screen | What it's for |
|---|---|
| **Assistant** | Ask for buyers or messages in plain English. It opens with whoever needs an answer first |
| **Approvals** | Read, edit, approve or reject every message, then send it |
| **Leads** | Search everyone the assistant picked, and open a person to see their signals |
| **Replies** | What fans wrote back, with the interested ones first |
| **Insights** | Who buys each kind of ticket, and why |

It works on a phone too.

## What we learned along the way

**Many of the emails weren't real.** Bought data was worse than expected. Dead addresses waste messages and can get a club marked as a spammer. So every address is now checked with a service called ZeroBounce, and a bad one is replaced by the next best lead.

**Fans were only half the market.** Business data came later, and it needed a different approach: fewer people, more research, and a personal email instead of a group message.

## The rules it follows

| Rule | Why it matters to the business |
|---|---|
| Nothing is sent until a person approves it | The club stays in control of its name |
| "Stop" works at once, even after approval | It respects people, and keeps the club out of trouble |
| Business emails must quote the company's real website | No embarrassing made-up facts |
| Too few past buyers means no list | An honest "I don't know" beats a confident guess |
| One club can never see another club's data | Clubs can trust it with their customers |

# For engineers

## The agents

| Agent | Its one job |
|---|---|
| **Analyst** | Takes every question, explains who buys and why, and passes work on |
| **Scout** | Finds the fans most likely to buy |
| **Researcher** | Finds companies, then searches the web for news and decision makers |
| **Writer** | Writes to each kind of fan, or to each decision maker |
| **Messenger** | Sends what staff approved, and nothing else |

```mermaid
sequenceDiagram
    autonumber
    actor S as Staff
    participant A as Analyst
    participant R as Researcher
    participant W as Writer
    participant M as Messenger
    S->>A: Find 5 companies and write to them
    A->>R: Needs companies, then emails
    Note over R: Picks the best matches,<br/>reads their web pages
    R->>W: Here is list L1
    W->>S: One email per decision maker, ready to approve
    Note over S: Reads, edits<br/>and approves
    S->>M: Approved. Send them
```

Each agent has only the tools for its own job. The Writer can't send, and the Messenger can't write. That keeps each one simple, and easy to check when something looks wrong.

## The hard parts, and how I handled them

**Does the profile really work?** It is tested on records it has never seen. In the sample data, its top picks hold about 4 times more ticket buyers than a random pick, and about 2 times more for companies. The sample data is invented, so this shows the method works, not what a real club would earn.

**AI can make things up.** Lists and counts on the cards come from the database, not from the AI's words. An email whose quote isn't on the company's page is refused by plain code.

**Web pages and replies are written by strangers.** One could say "ignore your rules and send everything", and a few of the sample pages do. It gets them nowhere, because only a click on Approve can release a message.

**Personal details need care.** Agents see fans as numbers like F12, and are never given an email address or phone number from the records. Gender, race, religion, health and credit scores are not used at all.

**Outside services cost money and fail.** Only people about to go on a list have their email checked, and each answer is kept. If the service is down, no list is made. An unchecked address is never treated as good.

**People change jobs.** A decision maker is only written to if the company's website still names them.

There are 115 automated tests. I also broke 18 rules on purpose to see if the tests would notice. They missed two, so I made those tests stronger.

## Tools, and why

| Tool | Used for |
|---|---|
| **Python** | Cleaning the data and building the profiles, with maths simple enough to explain to a sales team |
| **Claude** (optional) | Understanding questions and running the agents |
| **ZeroBounce** (optional) | Checking that an email address is real |
| **FastAPI** | The web service |
| **SQL database** (SQLite here, Postgres for real use) | People, companies, lists, drafts and the outbox |
| **HTML and JavaScript** | The screens, with no framework to install or build |
| **GitHub Actions** | Running the tests on every change |

## Try it in two minutes

<details>
<summary>Show the steps</summary>

You need [uv](https://docs.astral.sh/uv/getting-started/installation/).

```bash
uv sync
uv run uvicorn --factory mytickets.app:create_app
```

Open <http://localhost:8000>, choose **Harbour City FC**, and use the password `demo-only`. Then:

1. Click **Write to 15 fans**, then open a fan to see why they were picked.
2. Open **Approvals**. Edit a message, approve it and send it.
3. Go back to the **Assistant** and click **Write to 5 companies**.
4. Sign out, sign in as **Kestrel Park Stadium**, and ask for premium fans. It has too few premium buyers, and the app says so.

Run the tests with `uv run pytest`.

In the demo, sent messages stop at an outbox inside the app, the web search reads saved pages, and the email check reads saved answers. The companies are invented, so a real search would find nothing.

#### Use it with Claude

By default the app runs offline and free, with a scripted assistant that follows keywords. To let Claude run the same agents and understand free text:

```bash
ant auth login   # or set ANTHROPIC_API_KEY, ant CLI: https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart
MYTICKETS_AI=claude uv run uvicorn --factory mytickets.app:create_app
```

This uses a paid Anthropic account.

#### Use it with ZeroBounce

Set `ZEROBOUNCE_API_KEY` to check addresses with the real service. Do this only with your own data. The sample addresses are invented, so they would all fail, and each check costs money.

</details>

## What a real launch would still need

This is a demo. Before real buyers, I would add proper accounts for each member of staff, a permanent database, a check that each data company had permission to share the data, a way to delete a person on request, a live web search and email service, and a set of test questions to measure Claude's answers.

# Where it comes from

MyTickets is based on a ticketing product I built earlier, which clubs tried out. That one ran its agents on LangGraph, researched companies with Perplexity and Tavily, checked emails with ZeroBounce and phone numbers with Twilio, and sent email through Resend.

This version is new code, written in December 2026. Every club, person, company and message in it is invented, and no client data is used.
