"""Human review: a person approves the fraud transfer before it happens (LangGraph interrupt).

On only when the run asks for it (`configurable: {"hitl": True}`): the CLI's --approve flag, or LangGraph Studio. The
answer ("approve" or "override") is recorded, and the Outcome Collector uses overrides as labels.
"""
from __future__ import annotations

from langchain_core.runnables import RunnableConfig
from langgraph.types import interrupt

from ..state import CallState
from .common import note

NAME = "Care agent"


def human_review(state: CallState, config: RunnableConfig) -> dict:
    final = state["history"][-1]
    if final["action"] != "ESCALATE":
        return {}
    if not (config or {}).get("configurable", {}).get("hitl"):
        return {"review": {"decision": "not asked (approval step off in this run)"}}
    answer = interrupt({"question": "Shield recommends a warm transfer to Fraud. Approve?",
                        "risk": final["risk"], "verdict": final["verdict"], "reasons": final["reasons"]})
    decision = "approve" if str(answer).strip().lower() in {"approve", "a", "y", "yes", "true"} else "override"
    text = "Approved the warm transfer to Fraud" if decision == "approve" else \
        "Overrode Shield: no fraud transfer (recorded as a label for the learning loop)"
    return {"review": {"decision": decision}, "trace": [note(state, NAME, text, "action")]}
