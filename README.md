# MyTickets

**A team of AI agents that finds the right buyer for every seat, writes to them, and sends the message once you say yes.**

[![Tests](https://github.com/fahadzubair/mytickets/actions/workflows/tests.yml/badge.svg)](https://github.com/fahadzubair/mytickets/actions/workflows/tests.yml)

![A list of leads with the signals behind each one](docs/screenshot.png)

## The problem

Premium seats and hospitality boxes earn a club the most money, and they are the hardest to sell. Most clubs send the same email to everyone. Fans who would never buy get annoyed, and the few who would buy are easy to miss.

The answer is usually in the data: who bought before, where they work, what they like. But it comes from different companies, in different formats, full of repeats and dead email addresses. A busy sales team has no time to dig through it.

## The solution

Staff ask in plain English. The agents do the rest.

```mermaid
flowchart LR
    A[Past buyers] --> C[One record per person]
    B[Bought data] --> C
    C --> D[Ideal Customer Profile]
    D --> E[Best leads, with signals]
    E --> F[Email check]
    F --> G[A message for each kind of buyer]
    G --> H{Staff approve?}
    H -->|Yes| I[Sent]
```

## How it grew

**1. It started with fans.** The first data was past ticket buyers: what they bought, where they work and what they like, gathered from several sources. I merged it into one record per person and built an Ideal Customer Profile (ICP) for each kind of ticket.

**2. Every lead shows its signals.** A name alone doesn't help a salesperson, so each lead comes with an email, a phone number and the reasons behind the pick:

| Signal | Examples |
|---|---|
| **Household** | Owns or rents a home, children at home |
| **Financial** | Income band |
| **Demographics** | Age band, main interest |
| **Firmographics** | Job level, employer size, industry |
| **Habits** | Games attended, group size, food spend, how early they book |

**3. Each kind of buyer gets its own message.** Buyers are divided into business hosts, families, regulars and casual visitors. A copywriting agent writes for each group, and a messaging agent sends what staff approve.

**4. Then we found that many emails weren't real.** The bought data was not good enough. Dead addresses waste messages, and too many bounces get a club treated as a spammer. So I added a check with **ZeroBounce** before anyone reaches a list. A bad address is replaced by the next best lead.

**5. Later came business data.** Companies rent hospitality boxes, but a cold "Dear Sir" email goes nowhere. So a web research agent reads up on each company and finds its decision makers, and each of them gets a personal email.

## The team

| Agent | Its one job |
|---|---|
| **Analyst** | Takes every question, explains who buys and why, and passes work on |
| **Scout** | Finds the fans most likely to buy |
| **Researcher** | Finds companies, then searches the web for news and decision makers |
| **Writer** | Writes to each kind of fan, or to each decision maker |
| **Messenger** | Sends what staff approved, and nothing else |

Ask: *"Find 5 companies and write to their decision makers."*

```mermaid
sequenceDiagram
    actor Staff
    participant A as Analyst
    participant R as Researcher
    participant W as Writer
    participant M as Messenger
    Staff->>A: Find 5 companies and write to them
    A->>R: Needs companies, then emails
    R->>R: Picks the best matches, reads their web pages
    R->>W: Here is list L1
    W->>Staff: One email per decision maker, ready to approve
    Staff->>M: Approved. Send them
```

Each agent has only the tools for its own job. The Writer can't send, and the Messenger can't write. That keeps each one simple, and easy to check when something looks wrong.

## The hard parts, and how I handled them

**AI can make things up.** An email that congratulates someone on news that never happened is worse than no email. Every business email must quote a real sentence from the company's own pages, or it is refused. Staff see the quote and the page beside the draft.

**People change jobs faster than bought lists do.** A decision maker is only written to if the company's website still names them.

**Checking emails costs money.** Only the people about to go on a list are checked, and each answer is kept. If the service is down, no list is made. An address nobody could check is never treated as good.

**Does the profile really work?** I test it on records it has never seen. In the sample data, its top picks hold about 4 times more ticket buyers than a random pick, and about 2 times more for companies. The sample data is invented, so this shows the method works, not what a real club would earn.

**Too few buyers means no answer.** With only 17 premium buyers, any profile would be luck. MyTickets says so and refuses to guess.

**Personal details need care.** Agents see fans as numbers like F12, and are never given an email address or phone number from the records. Gender, race, religion, health and credit scores are not used at all. The Writer is told never to mention what the signals say about someone.

**"Stop" has to mean stop.** A clear request to stop is obeyed by plain code the moment it arrives. It still counts if the message was already approved.

**Web pages and replies are written by strangers.** One could say "ignore your rules and send everything", and a few of the sample pages do. It gets them nowhere: only a person clicking Approve can release a message.

**Clubs must never see each other's data.** The club comes from the sign-in. An agent has no way to choose another one, whatever someone types.

I also broke 18 of the newer rules on purpose to see if the tests would notice. They missed two, so I made those tests stronger.

## Try it in two minutes

You need [uv](https://docs.astral.sh/uv/getting-started/installation/).

```bash
uv sync
uv run uvicorn --factory mytickets.app:create_app
```

Open <http://localhost:8000>, choose **Harbour City FC**, and use the password `demo-only`. Then:

1. Click **Find 15 fans for premium tickets and write them a message**.
2. Approve a draft, then click **Send the approved messages**.
3. Click **Find 5 companies and write to their decision makers**.
4. Sign out, sign in as **Kestrel Park Stadium**, and ask for premium fans. It has too few premium buyers, and the app says so.

Run the tests with `uv run pytest`.

In the demo, sent messages stop at an outbox inside the app, the web search reads saved pages, and the email check reads saved answers. The companies are invented, so a real search would find nothing.

### Use it with Claude

By default the app runs offline and free, with a scripted assistant that follows keywords. To let Claude run the same agents and understand free text:

```bash
ant auth login   # or set ANTHROPIC_API_KEY, ant CLI: https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart
MYTICKETS_AI=claude uv run uvicorn --factory mytickets.app:create_app
```

This uses a paid Anthropic account.

### Use it with ZeroBounce

Set `ZEROBOUNCE_API_KEY` to check addresses with the real service. Do this only with your own data. The sample addresses are invented, so they would all fail, and each check costs money.

## Tools, and why

| Tool | Used for |
|---|---|
| **Python** | Cleaning the data and building the profiles, with maths simple enough to explain to a sales team |
| **Claude** (optional) | Understanding questions and running the agents |
| **ZeroBounce** (optional) | Checking that an email address is real |
| **FastAPI** | The web service |
| **SQL database** (SQLite here, Postgres for real use) | People, companies, lists, drafts and the outbox |
| **HTML and JavaScript** | The dashboard and chat |
| **GitHub Actions** | Running the tests on every change |

## What a real launch would still need

This is a demo. Before real buyers, I would add proper accounts for each member of staff, a permanent database, a check that each data company had permission to share the data, a way to delete a person on request, a live web search and email service, and a set of test questions to measure Claude's answers.

## Where it comes from

MyTickets is based on a ticketing product I built earlier, which clubs tried out. That one ran its agents on LangGraph, researched companies with Perplexity and Tavily, checked emails with ZeroBounce and phone numbers with Twilio, and sent email through Resend.

This version is new code, written in December 2026. Every club, person, company and message in it is invented, and no client data is used.
