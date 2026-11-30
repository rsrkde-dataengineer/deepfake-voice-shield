"""The shared call state every agent reads and writes (LangGraph state).

Keys written by agents running in parallel use reducers: `signals` merges, `history`, `trace` and `llm_cues` append.
In production this state is checkpointed per call (Memorystore for Redis), so a transfer continues the same state.
"""
from __future__ import annotations

import operator
from typing import Annotated, TypedDict


def merge(old: dict | None, new: dict | None) -> dict:
    return {**(old or {}), **(new or {})}


class CallState(TypedDict, total=False):
    # input
    call_id: str                 # e.g. "voice_clone" (the call is loaded from data/calls/)
    disabled: list[str]          # agents switched off (ablation: what breaks without each agent)
    counterfactual: bool         # count only the checks Shield itself asked for (set automatically when agents are off)
    # the call
    call: dict                   # metadata + turns (scripted in the prototype, streaming ASR in production)
    account: dict                # fictional account
    cursor: int                  # how many turns have been heard
    turns: list[dict]            # turns heard so far
    # agents' outputs
    pre_call: dict                                  # Gatekeeper: high-risk request, routing
    signals: Annotated[dict, merge]                 # one SignalResult (as a dict) per signal
    checks: dict                                    # Verifier: liveness and identity results
    consent: dict                                   # Concierge: assistant consent flow
    decision: dict                                  # Risk Arbiter: risk, verdict, action, reasons, pattern
    suggestion: dict                                # Supervisor: next best action and hint
    history: Annotated[list, operator.add]          # one snapshot per turn (decision + suggestion)
    trace: Annotated[list, operator.add]            # what each agent did, in order
    llm_cues: Annotated[list, operator.add]         # Conversation Analyst's LLM cues (advisory)
    review: dict                                    # the person's approval or override
    handoff: dict                                   # Scribe: handoff card, trust token, fraud referral, summary
