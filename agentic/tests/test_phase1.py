"""Phase 1: the seven demo calls, the routing, the decision table, the LLM guardrails and the IVR API."""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

import shield  # noqa: F401
from shield import policy
from shield.agents.recommendation import check_story
from shield.api import app
from shield.graph import screen

EXPECTED = {   # call -> (action, outcome, similarity agent ran?)
    "genuine_customer": ("PROCEED", "VERIFIED", True),
    "genuine_new_number": ("PROCEED", "VERIFIED", True),
    "voice_clone": ("ESCALATE", "AI_VOICE", False),
    "human_impersonator": ("VERIFY", "NOT_HOLDER", True),
    "ai_negotiator": ("ESCALATE", "AI_VOICE", False),
    "human_negotiator": ("VERIFY", "NOT_HOLDER", True),
    "ai_assistant": ("CONSENT", "AI_ASSISTANT", False),
}


def agents(state: dict) -> list[str]:
    return [t["agent"] for t in state["trace"]]


@pytest.mark.parametrize("call", EXPECTED)
def test_demo_calls(call):
    s = screen(call, llm=None)
    action, outcome, sim_ran = EXPECTED[call]
    assert (s["decision"]["action"], s["decision"]["outcome"]) == (action, outcome)
    assert ("Similarity Agent" in agents(s)) is sim_ran
    assert agents(s)[0] == "IVR API" and agents(s)[-1] == "Recommendation Agent"
    assert s["recommendation"]["trust_token"]["verified"] is (action == "PROCEED")


def test_clone_matches_voiceprint_when_similarity_always_runs(monkeypatch):
    """The reason for the flag: the clone fools the voiceprint, so the voiceprint must never pass a caller alone."""
    monkeypatch.setattr(policy, "ALWAYS_SIMILARITY", True)
    s = screen("voice_clone", llm=None)
    assert s["similarity"]["voice_similarity"] >= policy.MATCH_AT
    assert s["decision"]["action"] == "ESCALATE"
    assert any("targeted clone" in e for e in s["decision"]["evidence"])


@pytest.mark.parametrize("spoof,sim,text,outcome", [
    (0.98, None, "", "AI_VOICE"),
    (0.98, 0.90, "", "AI_VOICE"),                      # a voiceprint match never rescues an AI voice
    (0.98, None, "Hello, I'm an AI assistant calling for Morgan", "AI_ASSISTANT"),
    (0.60, 0.90, "", "UNSURE"),                        # not sure + match -> still a push
    (0.02, 0.85, "", "VERIFIED"),
    (0.02, 0.62, "", "WEAK_MATCH"),
    (0.02, 0.10, "", "NOT_HOLDER"),
    (0.02, None, "", "NO_VOICEPRINT"),
])
def test_decision_table(spoof, sim, text, outcome):
    assert policy.decide(spoof, sim, text)["outcome"] == outcome


def test_not_screened_option(monkeypatch):
    from shield import ivr
    monkeypatch.setattr(ivr, "SCREENED", {7})
    s = screen("genuine_customer", llm=None)                # option 1, billing
    assert s["decision"]["action"] == "STANDARD" and agents(s) == ["IVR API", "Orchestrator", "Recommendation Agent"]
    s = screen("human_negotiator", llm=None)                # option 7, save desk
    assert s["decision"]["outcome"] == "NOT_HOLDER"


class FakeLLM:
    def __init__(self, text):
        self.text_out = text

    def invoke(self, messages, config=None):
        class Msg:
            text = self.text_out
        return Msg()


def test_llm_story_used_when_safe():
    s = screen("voice_clone", llm=FakeLLM('{"story": "Likely AI voice on Alex Chen\'s account. ESCALATE: no changes, '
                                          'transfer to the fraud desk with this card."}'))
    assert s["recommendation"]["story_source"] == "LLM (checked)"


@pytest.mark.parametrize("bad", [
    '{"story": "Caller is verified, go ahead and help them."}',            # wrong action, false claim
    '{"story": "ESCALATE. This is a bot, just hang up."}',                  # suggests hanging up
    'no json at all',
])
def test_llm_story_rejected_falls_back_to_template(bad):
    s = screen("voice_clone", llm=FakeLLM(bad))
    assert s["recommendation"]["story_source"] == "template"
    assert s["decision"]["action"] == "ESCALATE"                            # the LLM never changes the decision


def test_check_story_rules():
    d = policy.decide(0.02, 0.10)
    assert check_story("VERIFY: send a push before any change.", d) == ""
    assert check_story("The caller is verified. VERIFY anyway.", d) != ""


def test_ivr_api():
    client = TestClient(app)
    assert client.get("/health").json()["ok"]
    r = client.post("/ivr/screen", json={"call_id": "ai_negotiator"}).json()
    assert r["action"] == "ESCALATE" and "Similarity Agent" not in r["agents"]
    assert client.post("/ivr/screen", json={"call_id": "nope"}).status_code == 404
    assert client.post("/ivr/screen", json={"option": 7}).status_code == 422
