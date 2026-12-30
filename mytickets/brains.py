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
        return getattr(self, agent)(asked, results, product, message, leads, lists[-1] if lists else None)

    def _call(self, name, **given):
        return Step(calls=[Call("call_1", name, given)], content=[{"type": "tool_use", "id": "call_1", "name": name, "input": given}])

    def analyst(self, asked, results, product, message, leads, found):
        if results and "traits" in results[0]:
            r = results[0]
            shared = "; ".join(f"{t['signal']} ({t['times_more_common']}x more common)" for t in r["traits"][:3])
            return Step(f"{r['ticket']} buyers stand out in these ways: {shared}. Tested on fans it had not seen, this profile "
                        f"found {r['better_than_random']} times more buyers than picking at random.")
        if results and "why" in results[0]:
            return Step(f"I can't give a fair profile for this ticket yet. {results[0]['why']}")
        if results:
            r = results[0]
            return Step(f"You have {r['fans']:,} fans on record, and {r['can_be_contacted']:,} may be contacted. "
                        f"{r['season_ticket_buyers']} bought a season ticket and {r['premium_buyers']} bought a premium ticket. "
                        "Ask me who buys premium tickets, or to find fans for them.")
        if message and found and not leads:
            return self._call("hand_off", to="writer", note=f"Write a message for list {found}.")
        if leads or message:
            return self._call("hand_off", to="scout", note=f"Find fans for {product} tickets." + (" Then get a message written." if message else ""))
        if _wants(asked, "repl", "write back", "wrote", "said", "saying", "feedback", "respon"):
            return self._call("hand_off", to="writer", note="Sum up what fans wrote back.")
        if _wants(asked, "premium", "season", "profile", "ideal", "icp"):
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

    def writer(self, asked, results, product, message, leads, found):
        if not results:
            return self._call("read_replies")
        counts = results[0]["counts"]
        if not message:
            told = ", ".join(f"{n} {kind}" for kind, n in sorted(counts.items(), key=lambda c: -c[1]))
            return Step(f"{sum(counts.values())} fans wrote back: {told}. Anyone who asked us to stop is already off every list.")
        if not found:
            return self._call("hand_off", to="scout", note="A message was asked for, but there is no list yet.")
        if len(results) == 1:
            worry = "Tell us how many of you are coming and we will help you find the right option." if counts.get("price") else "Reply with any questions."
            return self._call("draft_message", list=found, subject="A better way to watch the next game", body=(
                f"Hi {{first_name}},\n\nThank you for coming to our games. We think you would enjoy our "
                f"{'season' if product == 'season' else 'premium'} tickets.\n\n{worry}\n\nIf you would rather not hear from us, reply STOP."))
        return Step(f"I read the replies and drafted a message for {results[1]['recipients']} fans on list {found}. "
                    "It is waiting for you to approve. Nothing has been sent.")


def choose():
    """Claude is opt-in, because it costs money."""
    return ClaudeBrain() if os.environ.get("MYTICKETS_AI") == "claude" else ScriptedBrain()
