"""The Call Guardian graph: how the agents work together on one call (LangGraph).

    START ─► load ─► gatekeeper ─► risk_arbiter ─► supervisor ─┬─► listen ─┬─► voice_forensics ──────┐
                                       ▲                       │           ├─► conversation_analyst ─┤
                                       └───────────────────────┼───────────├─► verifier ─────────────┤
                                                               │           └─► concierge ────────────┘
                                                               └─► human_review ─► scribe ─► END   (after the last turn)

Before the call is answered the Gatekeeper sets the starting risk. Then, for every turn, the four specialists run in
parallel, the Risk Arbiter fuses their evidence and the Supervisor picks the next best action. After the last turn a
person approves a fraud transfer (if asked for), and the Scribe writes the handoff.

In the prototype `listen` replays a recorded call turn by turn; in production it receives turns from streaming ASR.
"""
from __future__ import annotations

from langgraph.graph import END, START, StateGraph

from vshield import session

from .agents import (concierge, conversation_analyst, gatekeeper, human_review, risk_arbiter, scribe, supervisor,
                     verifier, voice_forensics)
from .agents.common import note
from .state import CallState

SPECIALISTS = ["voice_forensics", "conversation_analyst", "verifier", "concierge"]
RUN_CONFIG = {"recursion_limit": 1000}


def load(state: CallState) -> dict:
    """Load the call and its (fictional) account; switch on counterfactual mode when agents are off."""
    call = state.get("call") or session.load_call(state["call_id"])
    account = state.get("account") or session.load_accounts()[call["account_id"]]
    t = call["telecom"]
    out = {"call_id": call["call_id"], "call": call, "account": account, "turns": [], "cursor": 0,
           "counterfactual": state.get("counterfactual", bool(state.get("disabled"))),
           "trace": [{"turn": -1, "agent": "Shield", "kind": "info",
                      "text": f"Incoming call {t['ani']} for {call['account_id']} ({account['name']}), "
                              f"IVR intent: {t['ivr_intent'].replace('_', ' ')}"}]}
    if state.get("disabled"):
        out["trace"].append({"turn": -1, "agent": "Shield", "kind": "off",
                             "text": "Agents switched off for this run: " + ", ".join(state["disabled"])})
    return out


def listen(state: CallState) -> dict:
    """The next turn of the conversation (streaming ASR in production; a recorded call here)."""
    turn = state["call"]["turns"][state["cursor"]]
    turns = (state.get("turns") or []) + [turn]
    who = "Caller" if turn["speaker"] == "caller" else "Agent"
    extra = {"event": turn["event"]} if turn.get("event") else {}
    return {"turns": turns, "cursor": state["cursor"] + 1,
            "trace": [note({"turns": turns}, who, turn["text"], "transcript", **extra)]}


def after_supervisor(state: CallState) -> str:
    return "listen" if state["cursor"] < len(state["call"]["turns"]) else "human_review"


def build(checkpointer=None):
    g = StateGraph(CallState)
    g.add_node("load", load)
    g.add_node("gatekeeper", gatekeeper)
    g.add_node("listen", listen)
    g.add_node("voice_forensics", voice_forensics)
    g.add_node("conversation_analyst", conversation_analyst)
    g.add_node("verifier", verifier)
    g.add_node("concierge", concierge)
    g.add_node("risk_arbiter", risk_arbiter)
    g.add_node("supervisor", supervisor)
    g.add_node("human_review", human_review)
    g.add_node("scribe", scribe)

    g.add_edge(START, "load")
    g.add_edge("load", "gatekeeper")
    g.add_edge("gatekeeper", "risk_arbiter")                 # pre-answer decision
    for s in SPECIALISTS:
        g.add_edge("listen", s)                              # fan-out: the specialists work in parallel
    g.add_edge(SPECIALISTS, "risk_arbiter")                  # fan-in: the Arbiter waits for all four
    g.add_edge("risk_arbiter", "supervisor")
    g.add_conditional_edges("supervisor", after_supervisor, ["listen", "human_review"])
    g.add_edge("human_review", "scribe")
    g.add_edge("scribe", END)
    return g.compile(checkpointer=checkpointer, name="Call Guardian").with_config(RUN_CONFIG)


graph = build()      # used by LangGraph Studio (langgraph.json) and by run_call()


def run_call(call_id: str, *, disabled: list[str] | None = None, counterfactual: bool | None = None,
             llm=..., call: dict | None = None) -> CallState:
    """Run one call end to end with no human approval step. llm=None forces rules only; default uses SHIELD_LLM."""
    inp: dict = {"call_id": call_id, "disabled": disabled or []}
    if counterfactual is not None:
        inp["counterfactual"] = counterfactual
    if call is not None:
        inp["call"] = call
    cfg: dict = {**RUN_CONFIG, "configurable": {}}
    if llm is not ...:
        cfg["configurable"]["llm"] = llm
    return graph.invoke(inp, cfg)
