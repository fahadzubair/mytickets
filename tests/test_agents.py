import anthropic
import pytest
from anthropic.types.beta import BetaMessage

from mytickets import agents
from mytickets.agents import BrainError, Call, Step
from mytickets.brains import ClaudeBrain, ScriptedBrain
from mytickets.tools import Toolbox


class Plays:
    """A brain that follows a fixed list of steps and remembers what it was shown."""
    def __init__(self, *steps):
        self.steps, self.seen = list(steps), []

    def step(self, agent, system, tools, messages):
        self.seen.append((agent, [t["name"] for t in tools], list(messages)))
        return self.steps.pop(0) if len(self.steps) > 1 else self.steps[0]


def use(name, **given):
    return Step(calls=[Call("c1", name, given)], content=[])


@pytest.fixture
def box(store):
    return Toolbox(store, "harbour")


def path(trail):
    return [(t["agent"], t["did"]) for t in trail]


def test_one_request_goes_through_the_team(box):
    text, trail = agents.answer(ScriptedBrain(), box, "Find 15 fans for premium tickets and write them a message", [])
    assert path(trail) == [("analyst", "hand_off"), ("scout", "find_leads"), ("scout", "hand_off"),
                           ("writer", "read_replies"), ("writer", "read_list")] + [("writer", "draft_message")] * 2
    assert "15 fans" in text and "Nothing has been sent" in text
    assert [c["type"] for c in box.cards] == ["leads", "replies"] + ["draft"] * 2
    assert sum(c["recipients"] for c in box.cards[2:]) == 15


def test_a_follow_up_uses_the_earlier_list(box):
    first, _ = agents.answer(ScriptedBrain(), box, "Find 7 fans for season tickets", [])
    history = [{"role": "user", "content": "Find 7 fans"}, {"role": "assistant", "content": first}]
    text, trail = agents.answer(ScriptedBrain(), box, "Now write to them", history)
    assert "7 fans" in text and ("scout", "find_leads") not in path(trail)


def test_only_approved_drafts_are_sent_and_only_once(store, box):
    agents.answer(ScriptedBrain(), box, "Find 15 fans for premium tickets and write them a message", [])
    ids = [c["id"] for c in box.cards if c["type"] == "draft"]
    text, trail = agents.answer(ScriptedBrain(), box, "Send the approved messages", [])
    assert "no approved message" in text and store._all("SELECT * FROM outbox") == []
    store.decide("harbour", ids[0], "approved")
    store.decide("harbour", ids[1], "rejected")
    text, trail = agents.answer(ScriptedBrain(), box, "Send the approved messages", [])
    assert "Approved drafts sent: 1." in text and "still waiting" not in text and path(trail)[-1] == ("messenger", "send_draft")
    went = store._all("SELECT draft, email, body FROM outbox")
    assert {w[0] for w in went} == {ids[0]} and not any("{" in w[2] for w in went)
    assert "no approved message" in agents.answer(ScriptedBrain(), box, "Send the approved messages", [])[0]
    assert store._all("SELECT count(*) FROM outbox")[0][0] == len(went)


def test_asking_about_replies_does_not_write_a_message(box):
    history = [{"role": "user", "content": "Find 7 fans"}, {"role": "assistant", "content": "Saved as list L1"}]
    text, trail = agents.answer(ScriptedBrain(), box, "What did fans write back?", history)
    assert "12 fans wrote back" in text and path(trail) == [("analyst", "hand_off"), ("writer", "read_replies")]


def test_a_small_club_hears_the_truth(store):
    text, _ = agents.answer(ScriptedBrain(), Toolbox(store, "kestrel"), "Find 10 fans for premium tickets", [])
    assert "guess" in text and "Tell the user" not in text


def test_an_agent_cannot_use_another_agents_tools(box):
    brain = Plays(use("find_leads", product="premium", count=5), Step("Sorry"))
    agents.answer(brain, box, "hi", [])
    assert "find_leads" not in brain.seen[0][1]
    assert brain.seen[1][2][-1]["content"][0]["is_error"] and box.cards == []


def test_the_note_reaches_the_next_agent(box):
    brain = Plays(use("hand_off", to="writer", note="Use list L1"), Step("Done"))
    agents.answer(brain, box, "hi", [])
    agent, _, messages = brain.seen[1]
    assert agent == "writer" and "Use list L1" in messages[-1]["content"]


def test_agents_cannot_go_round_in_circles(box):
    class Loops:
        steps = 0
        def step(self, agent, system, tools, messages):
            self.steps += 1
            return use("hand_off", to="writer" if agent != "writer" else "scout", note="you do it")
    brain = Loops()
    text, trail = agents.answer(brain, box, "hi", [])
    assert "stopped" in text and brain.steps == agents.MAX_STEPS and len(trail) == agents.MAX_HANDOFFS


class FakeClaude:
    """Returns real SDK message objects without calling the internet."""
    def __init__(self, *replies):
        self.beta = self.messages = self
        self.replies, self.sent = list(replies), []

    def create(self, **request):
        self.sent.append({**request, "messages": list(request["messages"])})
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        reason, content = reply
        return BetaMessage.model_validate({"id": "m", "type": "message", "role": "assistant", "model": "x", "stop_reason": reason,
                                           "content": content, "usage": {"input_tokens": 1, "output_tokens": 1}})


def tool(name, **given):
    return {"type": "tool_use", "id": "t1", "name": name, "input": given}


def test_claude_can_run_the_same_team(box):
    thinking = {"type": "thinking", "thinking": "", "signature": "s"}
    fake = FakeClaude(("tool_use", [tool("hand_off", to="scout", note="5 premium leads")]),
                      ("tool_use", [thinking, tool("find_leads", product="premium", count=5)]),
                      ("end_turn", [{"type": "text", "text": "Five fans are on list L1."}]))
    text, trail = agents.answer(ClaudeBrain(fake), box, "Find 5", [])
    assert text == "Five fans are on list L1." and path(trail) == [("analyst", "hand_off"), ("scout", "find_leads")]
    assert fake.sent[2]["messages"][-2]["content"][0].signature == "s"  # Handed back unchanged, as the API requires.
    assert fake.sent[2]["messages"][-1]["content"][0]["tool_use_id"] == "t1"


@pytest.mark.parametrize("reason", ["max_tokens", "refusal", "schema_enforcement_failed"])
def test_a_cut_off_answer_runs_no_tools(box, reason):
    with pytest.raises(BrainError):
        agents.answer(ClaudeBrain(FakeClaude((reason, [tool("club_overview")]))), box, "hi", [])


def test_a_lost_connection_is_a_brain_error(box):
    lost = anthropic.APIConnectionError(request=None)
    with pytest.raises(BrainError):
        agents.answer(ClaudeBrain(FakeClaude(lost)), box, "hi", [])
