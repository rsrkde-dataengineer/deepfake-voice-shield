"""Small helpers shared by the agents."""
from __future__ import annotations

from ..state import CallState


def turn_idx(state: CallState) -> int:
    """Index of the newest turn heard (-1 before the call is answered)."""
    return len(state.get("turns") or []) - 1


def is_off(state: CallState, agent: str) -> bool:
    return agent in (state.get("disabled") or [])


def note(state: CallState, agent: str, text: str, kind: str = "info", **extra) -> dict:
    """One line in the call trace. kind: info | alert | action | llm | transcript | off."""
    return {"turn": turn_idx(state), "agent": agent, "kind": kind, "text": text, **extra}


def newest(state: CallState) -> dict | None:
    turns = state.get("turns") or []
    return turns[-1] if turns else None


def previous_decision(state: CallState) -> dict:
    return state.get("decision") or {}


def first_turn(state: CallState) -> bool:
    return turn_idx(state) == 0
