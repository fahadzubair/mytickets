"""Two ways to decide an agent's next step, with the same tools and the same rules.

ClaudeBrain    understands free text. Needs an Anthropic account.
ScriptedBrain  follows keywords. Free, works offline, and used by the tests.
"""
import json
import os
import re

import anthropic

from .agents import BrainError, Call, Step

MODEL = "claude-opus-5-6"


class ClaudeBrain:
    def __init__(self, client=None):
        self.client = client or anthropic.Anthropic(timeout=90)

    def step(self, agent, system, tools, messages):
        try:
            reply = self.client.beta.messages.create(
                model=MODEL, max_tokens=16000, system=system, tools=tools, messages=messages,
                output_config={"effort": "medium"}, cache_control={"type": "ephemeral"},
                # If a safety check wrongly declines a request, another model answers it.
                betas=["server-side-fallback-2026-07-01"], fallbacks="default")
        except (anthropic.APIError, TypeError) as e:  # The SDK raises TypeError when it finds no sign-in.
            raise BrainError(type(e).__name__) from e
        if reply.stop_reason not in ("end_turn", "tool_use"):  # Cut-off or declined: its tool calls must not run.
            raise BrainError(f"stopped: {reply.stop_reason}")
        calls = [Call(b.id, b.name, b.input) for b in reply.content if b.type == "tool_use"]
        return Step("".join(b.text for b in reply.content if b.type == "text"), calls, reply.content)


WORDS = {  # What the scripted writer says to each kind of fan
    "business": ("Host your next client meeting at the game", "Good conversations happen away from the office."),
    "family": ("A day out the whole family will talk about", "Game day is better with everyone together."),
    "regular": ("Your seat, every game", "Thank you for being here week after week."),
    "casual": ("Come back for a better view", "It was good to have you with us."),
}


ROLES = {  # What the scripted writer says to each kind of decision maker
    "Chief Executive": "A box is a quiet place to talk with the people who matter most to your business.",
    "Head of Sales": "A box gives your team a relaxed way to spend time with clients.",
    "Head of Marketing": "A box is an easy way to host partners and make them feel welcome.",
    "People Director": "A box is a good way to say thank you to your team.",
}
COMPANIES = ("compan", "business", "corporate", "b2b", "decision maker", "hospitality")


def _wants(text, *words):
    return re.search(rf"\b({'|'.join(words)})", text, re.I)


class ScriptedBrain:
    def step(self, agent, system, tools, messages):
        start = max(i for i, m in enumerate(messages) if m["role"] == "user" and isinstance(m["content"], str))
        question = messages[start]["content"]
        asked = question.split("\n\n[Note")[0]
        done = [r for m in messages[start + 1:] if m["role"] == "user" for r in m["content"]]
        failed = next((r["content"] for r in done if r.get("is_error")), None)
        if failed:
            return Step(failed.replace(" Tell the user that.", ""))
        results = [json.loads(r["content"]) for r in done]
        product = "season" if _wants(asked, "season") else "premium"
        message = _wants(asked, "message", "write(?! back)", "draft", "email", "invite")
        leads = _wants(asked, "find", "lead", "who should", "list of", "top", "best fans")
        earlier = [m["content"] for m in messages[:start] if isinstance(m["content"], str)]
        lists = re.findall(r"\bL\d+\b", question) or ([] if leads else re.findall(r"\bL\d+\b", " ".join(earlier)))
        named = re.search(r"\bL\d+\b", asked)  # A list named in the question beats anything said earlier
        about_them = message and not leads and lists and not named and earlier and _wants(earlier[-1], *COMPANIES)  # "Now write to them"
        if _wants(question, *COMPANIES) or about_them:
            product = "hospitality"
        return getattr(self, agent)(asked, results, product, message, leads, lists[-1] if lists else None)

    def _call(self, name, **given):
        return self._calls((name, given))

    def _calls(self, *wanted):
        calls = [Call(f"call_{n}", name, given) for n, (name, given) in enumerate(wanted, 1)]
        return Step(calls=calls, content=[{"type": "tool_use", "id": c.id, "name": c.name, "input": c.input} for c in calls])

    def analyst(self, asked, results, product, message, leads, found):
        if results and "traits" in results[0]:
            r = results[0]
            shared = "; ".join(f"{t['signal']} ({t['times_more_common']}x more common)" for t in r["traits"][:3])
            return Step(f"{r['ticket']} buyers stand out in these ways: {shared}. Tested on records it had not seen, this profile "
                        f"found {r['better_than_random']} times more buyers than picking at random.")
        if results and "why" in results[0]:
            return Step(f"I can't give a fair profile for this ticket yet. {results[0]['why']}")
        if results:
            r = results[0]
            return Step(f"You have {r['fans']:,} fans on record, and {r['can_be_contacted']:,} may be contacted. "
                        f"{r['season_ticket_buyers']} bought a season ticket and {r['premium_buyers']} bought a premium ticket. "
                        "Ask me who buys premium tickets, or to find fans for them.")
        if _wants(asked, "send") and not leads and not _wants(asked, "write", "draft"):
            return self._call("hand_off", to="messenger", note="Send the approved drafts.")
        if message and found and not leads:
            return self._call("hand_off", to="writer", note=f"Write a message for {'company ' if product == 'hospitality' else ''}list {found}.")
        if (leads or message) and product == "hospitality":
            return self._call("hand_off", to="researcher", note="Find companies and their decision makers." + (" Then get emails written." if message else ""))
        if leads or message:
            return self._call("hand_off", to="scout", note=f"Find fans for {product} tickets." + (" Then get a message written." if message else ""))
        if _wants(asked, "repl", "write back", "wrote", "said", "saying", "feedback", "respon"):
            return self._call("hand_off", to="writer", note="Sum up what fans wrote back.")
        if _wants(asked, "premium", "season", "profile", "ideal", "icp", *COMPANIES):
            return self._call("buyer_profile", product=product)
        return self._call("club_overview")

    def scout(self, asked, results, product, message, leads, found):
        if not results:
            number = re.search(r"\b\d+\b", asked)
            return self._call("find_leads", product=product, count=int(number[0]) if number else 20)
        r = results[0]
        if message:
            return self._call("hand_off", to="writer", note=f"Write a message for list {r['list']}.")
        removed = f" I left out {r['bad_emails_removed']} whose email address failed the check." if r["bad_emails_removed"] else ""
        return Step(f"I picked the {r['found']} best matches from {r['chosen_from']:,} fans who may be contacted and don't have "
                    f"this ticket yet.{removed} They are saved as list {r['list']}, with the signals behind each pick. Ask me to write a message for them.")

    def researcher(self, asked, results, product, message, leads, found):
        if not results:
            number = re.search(r"\b\d+\b", asked)
            return self._call("find_companies", count=int(number[0]) if number else 5)
        if len(results) == 1:
            return self._call("research_companies", list=results[0]["list"])
        r = results[1]
        if message:
            return self._call("hand_off", to="writer", note=f"Write to the decision makers on company list {r['list']}.")
        return Step(f"I found {r['researched']} companies and searched the web for each. {r['decision_makers']} decision makers can be "
                    f"written to, and I left out {r['left_out']}. The companies are saved as list {r['list']}. Ask me to write to them.")

    def write_to_companies(self, results, found):
        if not results:
            return self._call("read_research", list=found)
        if len(results) == 1:
            emails = []
            for c in results[0]["companies"]:
                news = next((p["text"] for p in c["pages"] if p["url"].endswith("/news")), None)
                if not news:
                    continue
                quote = news.split(". ")[0] + "."
                emails += [("draft_company_email", {
                    "person": p["person"], "quote": quote, "subject": f"An idea for {c['company']}", "body": (
                        f"Hi {{first_name}},\n\nI read on your website that {quote} Congratulations.\n\n{ROLES[p['title']]} "
                        "Would you like to see one at our next game?\n\nIf you would rather not hear from us, reply STOP.")}) for p in c["people"]]
            return self._calls(*emails) if emails else Step("I found nobody at these companies who can be written to.")
        return Step(f"I wrote {len(results) - 1} personal emails, one for each decision maker. Each is built on a sentence from their "
                    "company's own website. They are waiting for you to approve. Nothing has been sent.")

    def writer(self, asked, results, product, message, leads, found):
        if product == "hospitality" and found and message:
            return self.write_to_companies(results, found)
        if not results:
            return self._call("read_replies")
        counts = results[0]["counts"]
        if not message:
            told = ", ".join(f"{n} {kind}" for kind, n in sorted(counts.items(), key=lambda c: -c[1]))
            return Step(f"{sum(counts.values())} fans wrote back: {told}. Anyone who asked us to stop is already off every list.")
        if not found:
            return self._call("hand_off", to="scout", note="A message was asked for, but there is no list yet.")
        if len(results) == 1:
            return self._call("read_list", list=found)
        if len(results) == 2:
            ticket, worry = results[1]["ticket"].lower(), "Tell us how many of you are coming and we will help you find the right option."
            return self._calls(*[("draft_message", {"list": found, "kind": kind, "subject": WORDS[kind][0], "body": (
                f"Hi {{first_name}},\n\n{WORDS[kind][1]} We think a {ticket} would suit you.\n\n"
                f"{worry if counts.get('price') else 'Reply with any questions.'}\n\nIf you would rather not hear from us, reply STOP.")})
                for kind in results[1]["kinds"]])
        drafts = results[2:]
        return Step(f"I read the replies and wrote {len(drafts)} messages for the {sum(d['recipients'] for d in drafts)} fans on list {found}, "
                    "one for each kind of fan. They are waiting for you to approve. Nothing has been sent.")

    def messenger(self, asked, results, product, message, leads, found):
        if not results:
            return self._call("list_drafts")
        drafts = results[0]["drafts"]
        waiting = sum(d["status"] == "waiting" for d in drafts)
        still = f" Drafts still waiting for you: {waiting}." if waiting else ""
        if len(results) > 1:
            return Step(f"Done. Approved drafts sent: {len(results) - 1}. People reached: {sum(r['sent'] for r in results[1:])}.{still}")
        ready = [("send_draft", {"draft": d["draft"]}) for d in drafts if d["status"] == "approved"]
        return self._calls(*ready) if ready else Step(f"There is no approved message to send.{still}")


def choose():
    """Claude is opt-in, because it costs money."""
    return ClaudeBrain() if os.environ.get("MYTICKETS_AI") == "claude" else ScriptedBrain()
