# StandSense

**Helps stadiums and clubs find the right fan for every seat, and gives them a chatbot to do it with.**

[![Tests](https://github.com/fahadzubair/standsense/actions/workflows/tests.yml/badge.svg)](https://github.com/fahadzubair/standsense/actions/workflows/tests.yml)

![One question passing through three agents](docs/screenshot.png)

## The problem

Premium seats earn a club the most money, and they are the hardest to sell. Most clubs send the same email to everyone. Fans who would never buy get annoyed, and the few who would buy are easy to miss.

The answer is usually in the data. But it comes from different companies, in different formats, full of repeats and mistakes. A busy sales team has no time to dig through it.

## The solution

1. **Bring the data together.** Ticket files from different companies become one record per fan.
2. **Learn who buys.** StandSense builds an Ideal Customer Profile (ICP) for season tickets and for premium tickets.
3. **Find more fans like them.** It picks the best matches and says why it picked each one.
4. **Just ask.** Staff type a question in plain English, and a team of agents does the work.

```mermaid
flowchart LR
    A[Attendance file] --> D[One record per fan]
    B[Sales file] --> D
    C[Fan profile file] --> D
    D --> E[Ideal Customer Profile]
    E --> F[Best-matching fans]
    F --> G[Draft message]
    G --> H{Staff approve?}
```

## One question, three agents

Ask: *"Find 15 fans for premium tickets and write them a message."*

```mermaid
sequenceDiagram
    actor Staff
    participant A as Analyst
    participant S as Scout
    participant W as Writer
    Staff->>A: Find 15 fans and write to them
    A->>S: Needs leads, then a message
    S->>S: Picks the 15 best matches
    S->>W: Here is list L1
    W->>W: Reads what fans wrote back, then drafts
    W->>Staff: Draft is ready for you to approve
```

Each agent has one job and only the tools for that job. The Scout can't write messages, and the Writer can't pick fans. That keeps each one simple, and easy to check when something looks wrong.

## The hard parts, and how I handled them

**Does the profile really work?** I test it on fans it has never seen. In the sample data, its top picks hold about 4 times more buyers than a random pick. I also tested it on buyers chosen by coin flip, where it correctly finds nothing. The sample fans are invented, so this shows the method works, not what a real club would earn.

**A small club has too few buyers.** With only 17 premium buyers, any profile would be luck. StandSense says so and refuses to guess.

**AI can make up numbers.** Lists, names and counts on the cards come straight from the database, not from the AI's words.

**Fan details should stay private.** Agents see fan numbers like F12, not names or email addresses from the fan records. The app adds the names on screen. Email addresses and phone numbers inside fan replies are hidden too.

**"Stop" has to mean stop.** A clear request to stop is obeyed by plain code the moment it arrives, even if that fan is already on a saved list. Fans who never clearly said yes are never picked.

**Clubs must never see each other's fans.** The club comes from the sign-in. An agent has no way to choose another one, whatever someone types.

**A fan's reply could try to trick the AI.** The agents have no way to send anything. The most they can do is save a draft, and a person decides. Drafts that mention a price or an offer are flagged.

**Bought data is messy.** Bad rows are skipped and listed with the reason. Repeated orders are counted once.

I also broke 15 of these rules on purpose to see if the tests would notice. They missed one, so I made that test stronger.

## Try it in two minutes

You need [uv](https://docs.astral.sh/uv/getting-started/installation/).

```bash
uv sync
uv run uvicorn --factory standsense.app:create_app
```

Open <http://localhost:8000>, choose **Harbour City FC**, and use the password `demo-only`. Then:

1. Click **Find 15 fans for premium tickets and write them a message**.
2. Watch the work pass between the agents, then approve the draft.
3. Sign out, sign in as **Kestrel Park Stadium**, and ask the same thing. It has too few premium buyers, and the app says so.

Run the tests with `uv run pytest`.

### Use it with Claude

By default the app runs offline and free, with a scripted assistant that follows keywords. To let Claude run the same agents and understand free text:

```bash
ant auth login   # or set ANTHROPIC_API_KEY, ant CLI: https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart
STANDSENSE_AI=claude uv run uvicorn --factory standsense.app:create_app
```

This uses a paid Anthropic account.

## Tools, and why

| Tool | Used for |
|---|---|
| **Python** | Cleaning the data and building the profiles, with maths simple enough to explain to a sales team |
| **Claude** (optional) | Understanding questions and running the agents |
| **FastAPI** | The web service |
| **SQL database** (SQLite here, Postgres for real use) | Fans, lists and drafts |
| **HTML and JavaScript** | The dashboard and chat |
| **GitHub Actions** | Running the tests on every change |

## What a real launch would still need

This is a demo. Before real fans, I would add proper accounts for each member of staff, a permanent database, a check that each data company had permission to share the data, a way to delete a fan on request, a real email service, and a set of test questions to measure Claude's answers.

## Where it comes from

StandSense is based on a ticketing product I built earlier, which clubs tried out. This version is new code, written in December 2026. Every club, fan and message in it is invented, and no client data is used.
