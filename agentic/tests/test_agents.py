"""The agent team must reproduce the verified engine exactly, every agent must matter, and every LLM step must be safe.

    cd agentic && .venv/bin/python -m pytest -q
"""
from __future__ import annotations

import json

import pytest
from langchain_core.messages import AIMessage
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command

from shield_agents import ablation, business, learning, registry, tools
from shield_agents.graph import RUN_CONFIG, build, run_call
from vshield import session

CALLS = session.list_calls()


# ---- parity with the verified engine -------------------------------------------------------------------------------
@pytest.mark.parametrize("call_id", CALLS)
def test_agents_reproduce_the_verified_engine_turn_by_turn(call_id):
    ref = session.CallSession(session.load_call(call_id)).run()
    hist = run_call(call_id, llm=None)["history"]
    assert len(hist) == len(ref)
    for a, b in zip(hist, ref):
        assert a["risk"] == pytest.approx(b.risk) and a["action"] == b.action and a["verdict"] == b.verdict
        assert (a["check"] or {}).get("type") == (b.suggested_challenge or {}).get("type")


@pytest.mark.parametrize("call_id", CALLS)
def test_final_outcome_matches_the_expected_action(call_id):
    st = run_call(call_id, llm=None)
    assert st["history"][-1]["action"] == session.load_call(call_id)["expected_action"]
    assert st["handoff"]["card"] and st["handoff"]["trust_token"]["verified"] == (call_id.startswith("genuine"))


def test_counterfactual_replay_of_the_full_team_changes_nothing():
    for c in CALLS:
        a, b = run_call(c, llm=None)["history"], run_call(c, counterfactual=True, llm=None)["history"]
        assert [(h["risk"], h["action"]) for h in a] == [(h["risk"], h["action"]) for h in b]


# ---- every agent earns its place -----------------------------------------------------------------------------------
def test_switching_off_any_agent_breaks_or_degrades_at_least_one_call():
    res = ablation.run()
    for agent, s in res["summary"].items():
        assert s["wrong"] + s["degraded"] >= 1, agent
    rows = {(r["agent"], r["call"]): r for r in res["rows"]}
    assert rows[("voice_forensics", "human_negotiator")]["grade"] == "wrong"          # missed without the voiceprint
    assert rows[("conversation_analyst", "ai_assistant")]["grade"] == "wrong"         # assistant sent to Fraud
    assert rows[("verifier", "genuine_new_number")]["grade"] == "wrong"               # genuine customer held


# ---- the LLM: optional, validated, never decides -------------------------------------------------------------------
class FakeLLM:
    """Answers like an LLM. mode: good | bad | broken."""

    def __init__(self, mode: str):
        self.mode = mode

    def invoke(self, messages, config=None):
        if self.mode == "broken":
            raise ConnectionError("no network")
        system, user = messages[0][1], json.loads(messages[1][1]) if messages[1][1].startswith("{") else {}
        if "Conversation Analyst" in system:
            latest = user["latest_caller_turn"]
            cues = [{"type": "pressure", "quote": " ".join(latest.split()[:3]), "why": "test"},
                    {"type": "pressure", "quote": "words the caller never said", "why": "invented"}]
            return AIMessage(content=json.dumps({"cues": cues if self.mode == "good" else cues[1:]}))
        if "Call Guardian" in system:
            allowed = list(user["ALLOWED"])
            out = {"action": allowed[0], "hint": "Ask the check calmly and hold any changes."} if self.mode == "good" \
                else {"action": "hang_up", "hint": "Hang up now."}
            return AIMessage(content="Sure! " + json.dumps(out))
        if "Scribe" in system:
            good = f"Fraud risk is {user['risk_percent']}. Treat as {user['action']}: fraud check, verify, proceed, " \
                   f"assistant as appropriate."
            return AIMessage(content=json.dumps({"summary": good if self.mode == "good" else
                                                 "Caller verified, no re-verification needed."}))
        return AIMessage(content=json.dumps({"summary": "Keep the champion in shadow."}))


@pytest.mark.parametrize("call_id", ["voice_clone", "human_impersonator", "ai_assistant"])
def test_llm_answers_are_used_but_never_change_the_decision(call_id):
    rules, withllm = run_call(call_id, llm=None), run_call(call_id, llm=FakeLLM("good"))
    assert [(h["risk"], h["action"], h["verdict"]) for h in rules["history"]] == \
           [(h["risk"], h["action"], h["verdict"]) for h in withllm["history"]]
    assert any(h["hint_source"] == "llm" for h in withllm["history"])
    assert withllm["handoff"]["summary_source"] == "llm"
    assert withllm["llm_cues"] and all(c["quote"] != "words the caller never said" for c in withllm["llm_cues"])
    assert any("did not quote the transcript" in t["text"] for t in withllm["trace"])


def test_unsafe_llm_answers_are_rejected_and_rules_are_used():
    st = run_call("voice_clone", llm=FakeLLM("bad"))
    assert all(h["hint_source"] == "policy" for h in st["history"])
    assert all(h["next_action"] in registry.NEXT_ACTIONS for h in st["history"])
    assert st["handoff"]["summary_source"] == "template" and not st.get("llm_cues")
    assert any("LLM suggestion rejected" in t["text"] for t in st["trace"])
    assert any("LLM summary rejected" in t["text"] for t in st["trace"])


def test_llm_outage_falls_back_to_rules():
    st = run_call("ai_negotiator", llm=FakeLLM("broken"))
    assert st["history"][-1]["action"] == "ESCALATE" and st["handoff"]["summary_source"] == "template"
    assert any("LLM call failed" in t["text"] for t in st["trace"])


# ---- people approve ------------------------------------------------------------------------------------------------
def test_fraud_transfer_waits_for_a_person_and_records_an_override():
    g = build(InMemorySaver())
    cfg = {**RUN_CONFIG, "configurable": {"thread_id": "t1", "hitl": True, "llm": None}}
    res = g.invoke({"call_id": "voice_clone"}, cfg)
    assert "__interrupt__" in res and "handoff" not in res
    res = g.invoke(Command(resume="override"), cfg)
    assert res["review"]["decision"] == "override" and res["handoff"]["card"]


def test_no_approval_step_for_a_genuine_customer():
    g = build(InMemorySaver())
    cfg = {**RUN_CONFIG, "configurable": {"thread_id": "t2", "hitl": True, "llm": None}}
    res = g.invoke({"call_id": "genuine_customer"}, cfg)
    assert "__interrupt__" not in res and res["handoff"]["trust_token"]["verified"]


# ---- learning loop, catalogue, business case -----------------------------------------------------------------------
def test_learning_loop_keeps_the_champion_and_writes_a_report():
    res = learning.graph.invoke({}, {"configurable": {"llm": None}})
    assert res["outcomes"]["correct"] == 7
    assert "SHADOW" in res["steward"]["decision"]
    assert res["calibration"]["telephone"]["false_alarms_now"] <= learning.FALSE_ALARM_BUDGET
    assert learning.REPORT.exists()


def test_every_agent_in_the_catalogue_has_real_tools():
    names = {t.name for t in tools.ALL_TOOLS}
    for a in registry.AGENTS:
        assert set(a["tools"]) <= names, a["key"]
    assert set(registry.SIGNAL_OWNER.values()) <= {a["key"] for a in registry.AGENTS}


def test_business_case_pays_back_within_weeks_and_survives_stress():
    h = business.headline()
    assert h["total_build"] == 55_000 + business.agentic_build()[2]
    assert h["payback_full_scale_all_verified"] < 30
    assert h["payback_full_scale_half_verified"] < 60
    assert h["payback_stress_x2_30pct"] < 183
