"""The phase-1 graph: IVR API -> Orchestrator -> Synthetic / Similarity -> Recommendation -> handoff.

    from shield.graph import screen
    screen("voice_clone")                                   # replay a demo call (stored model scores)
    screen(request={"account_id": "ACC-1003", "option": 7, "audio_path": "/path/sample.wav"})   # live models
"""
from __future__ import annotations

from langgraph.graph import END, START, StateGraph

from .agents.orchestrator import ivr_intake, orchestrator, route
from .agents.recommendation import recommendation_agent
from .agents.voice import similarity_agent, synthetic_agent
from .state import ScreenState


def build():
    g = StateGraph(ScreenState)
    g.add_node("ivr_intake", ivr_intake)
    g.add_node("orchestrator", orchestrator)
    g.add_node("synthetic", synthetic_agent)
    g.add_node("similarity", similarity_agent)
    g.add_node("recommendation", recommendation_agent)
    g.add_edge(START, "ivr_intake")
    g.add_edge("ivr_intake", "orchestrator")
    g.add_conditional_edges("orchestrator", route, ["synthetic", "similarity", "recommendation"])
    g.add_edge("synthetic", "orchestrator")
    g.add_edge("similarity", "orchestrator")
    g.add_edge("recommendation", END)
    return g.compile()


graph = build()


def screen(call_id: str | None = None, *, request: dict | None = None, llm=..., tags: list | None = None) -> dict:
    """Run one IVR screening. llm=None forces rules only; leave it out to use SHIELD_LLM."""
    configurable = {} if llm is ... else {"llm": llm}
    name = call_id or f"live {request.get('account_id') if request else ''}"
    return graph.invoke({"call_id": call_id, "request": request, "trace": []},
                        config={"configurable": configurable, "run_name": f"Shield IVR screen: {name}",
                                "tags": ["shield-phase1", *(tags or [])]})
