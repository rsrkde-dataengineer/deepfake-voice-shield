"""Phase 1: the seven demo calls, the routing, where Shield listens (IVR / agent), the decision table, the LLM
guardrails and the API."""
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
    assert (r["status"], r["decided"], r["path"]) == ("decided", "ivr", "A")
    assert client.post("/ivr/screen", json={"call_id": "nope"}).status_code == 404
    assert client.post("/ivr/screen", json={"option": 7}).status_code == 422


# ---- where Shield listens: voice IVR (A), keypad IVR (B), voice IVR not sure (C) ----------------------------------

def where_agents_ran(state: dict) -> list[str]:
    """'ivr' / 'agent' for each model run, in order."""
    return [c["where"] for c in state["checks"]]


@pytest.mark.parametrize("call", EXPECTED)
def test_voice_ivr_sure_is_decided_in_the_ivr(call):
    s = screen(call, llm=None)
    assert (s["decision"]["path"], s["decision"]["where"]) == ("A", "ivr")
    assert "Agent call API" not in agents(s)                 # never reaches the agent check
    if s["decision"]["action"] == "ESCALATE":
        assert s["decision"]["route"].startswith("Contained in the IVR")


@pytest.mark.parametrize("call", EXPECTED)
def test_keypad_ivr_is_checked_with_the_agent(call):
    s = screen(call, ivr_type="keypad", llm=None)
    action, outcome, _ = EXPECTED[call]
    assert (s["decision"]["action"], s["decision"]["outcome"]) == (action, outcome)
    assert (s["decision"]["path"], where_agents_ran(s)) == ("B", ["agent"])
    assert agents(s).index("Agent call API") < agents(s).index("Synthetic Voice Agent")   # no model runs in the IVR
    if action == "ESCALATE":
        assert s["decision"]["route"].startswith("Contained during the agent call")


@pytest.mark.parametrize("call", EXPECTED)
def test_short_ivr_answer_listens_longer_with_the_agent(call):
    s = screen(call, ivr_seconds=3, llm=None)
    action, outcome, _ = EXPECTED[call]
    assert (s["decision"]["action"], s["decision"]["outcome"]) == (action, outcome)
    assert s["decision"]["path"] == "C" and where_agents_ran(s) == ["ivr", "agent"]
    assert s["checks"][0]["outcome"] == "TOO_SHORT" and s["checks"][0]["spoof"] is None   # 3 s: models not run
    assert s["checks"][1]["seconds"] > s["checks"][0]["seconds"]                          # it heard more


def fake_scores(ivr_scores: dict):
    """Stored scores, but with the given scores for the IVR answer (15 s window)."""
    from shield import models
    real = models.stored_scores

    def scores(call_id, heard=15.0):
        return ivr_scores if heard <= 15.0 else real(call_id, 30.0)
    return scores


@pytest.mark.parametrize("ivr_scores,first", [
    ({"spoof_probability": 0.62, "voice_similarity": 0.95}, "UNSURE"),       # voice may be synthetic
    ({"spoof_probability": 0.02, "voice_similarity": 0.63}, "WEAK_MATCH"),   # weak voiceprint match
])
def test_not_sure_in_the_ivr_is_settled_by_the_agent_check(monkeypatch, ivr_scores, first):
    from shield import models
    monkeypatch.setattr(models, "stored_scores", fake_scores(ivr_scores))
    s = screen("ai_negotiator", llm=None)                   # the agent check hears the real AI voice
    assert [c["outcome"] for c in s["checks"]] == [first, "AI_VOICE"]
    assert (s["decision"]["action"], s["decision"]["path"], s["decision"]["where"]) == ("ESCALATE", "C", "agent")
    s = screen("voice_clone", llm=None, ivr_type="voice")
    assert s["decision"]["path"] == "C" and s["decision"]["action"] == "ESCALATE"


def test_policy_where_rules():
    assert policy.decide(None, None, seconds=3)["outcome"] == "TOO_SHORT"
    assert policy.NOT_SURE == {"UNSURE", "WEAK_MATCH", "TOO_SHORT"}
    assert policy.classify(0.98, None, seconds=3) == "TOO_SHORT"            # too little speech wins
    assert policy.path_of([{"where": "ivr"}]) == "A"
    assert policy.path_of([{"where": "agent"}]) == "B"
    assert policy.path_of([{"where": "ivr"}, {"where": "agent"}]) == "C"


def test_ivr_stops_with_a_provisional_card_when_the_agent_check_is_needed():
    s = screen("voice_clone", ivr_type="keypad", upto="ivr", llm=None)
    d = s["decision"]
    assert (d["action"], d["path"], d["verified"]) == ("CHECKING", "B", False)
    assert "Synthetic Voice Agent" not in agents(s)
    assert s["recommendation"]["trust_token"]["verified"] is False


def test_api_two_steps_keypad_and_short_answer():
    client = TestClient(app)
    for body, path in [({"call_id": "voice_clone", "ivr_type": "keypad"}, "B"),
                       ({"call_id": "voice_clone", "ivr_seconds": 3}, "C")]:
        r = client.post("/ivr/screen", json=body).json()
        assert (r["status"], r["action"]) == ("check_with_agent", "CHECKING") and r["screen_id"]
        r2 = client.post("/call/screen", json={"screen_id": r["screen_id"]}).json()
        assert (r2["status"], r2["action"], r2["decided"], r2["path"]) == ("decided", "ESCALATE", "agent", path)
        assert client.post("/call/screen", json={"screen_id": r["screen_id"]}).status_code == 404   # used once
    assert client.post("/call/screen", json={"screen_id": "nope"}).status_code == 404
