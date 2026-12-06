"""The phase-1 graph: Shield listens where it can hear the caller.

    IVR API -> Orchestrator -> Synthetic / Similarity (the IVR check, voice IVR)
            -> [Agent call API -> Synthetic / Similarity (the agent check: keypad IVR, or the IVR check not sure)]
            -> Recommendation -> handoff

    from shield.graph import screen
    screen("voice_clone")                          # voice IVR, full answer: decided in the IVR (path A)
    screen("voice_clone", ivr_seconds=3)           # voice IVR, 3 s answer: too short, checked again with the agent (C)
    screen("voice_clone", ivr_type="keypad")       # keypad IVR: checked with the agent (B)
    screen(request={"account_id": "ACC-1003", "option": 7, "audio_path": "/path/ivr.wav",
                    "agent_audio_path": "/path/agent.wav"})                   # live models
"""
from __future__ import annotations

from langgraph.graph import END, START, StateGraph

from .agents.orchestrator import agent_intake, ivr_intake, orchestrator, route
from .agents.recommendation import recommendation_agent
from .agents.voice import similarity_agent, synthetic_agent
from .state import ScreenState


def build():
    g = StateGraph(ScreenState)
    g.add_node("ivr_intake", ivr_intake)
    g.add_node("orchestrator", orchestrator)
    g.add_node("synthetic", synthetic_agent)
    g.add_node("similarity", similarity_agent)
    g.add_node("agent_intake", agent_intake)
    g.add_node("recommendation", recommendation_agent)
    g.add_edge(START, "ivr_intake")
    g.add_edge("ivr_intake", "orchestrator")
    g.add_conditional_edges("orchestrator", route, ["synthetic", "similarity", "agent_intake", "recommendation"])
    for node in ("synthetic", "similarity", "agent_intake"):
        g.add_edge(node, "orchestrator")
    g.add_edge("recommendation", END)
    return g.compile()


graph = build()


def screen(call_id: str | None = None, *, request: dict | None = None, ivr_type: str = "voice",
           ivr_seconds: float | None = None, upto: str = "call", llm=..., tags: list | None = None) -> dict:
    """Screen one call. upto="ivr" stops after the IVR (what POST /ivr/screen returns). llm=None forces rules only."""
    configurable = {} if llm is ... else {"llm": llm}
    name = call_id or f"live {request.get('account_id') if request else ''}"
    state = {"call_id": call_id, "request": request, "ivr_type": ivr_type, "upto": upto, "trace": [], "checks": []}
    if ivr_seconds is not None:
        state["ivr_seconds"] = ivr_seconds
    return graph.invoke(state, config={"configurable": configurable, "run_name": f"Shield screen: {name}",
                                       "tags": ["shield-phase1", *(tags or [])]})
