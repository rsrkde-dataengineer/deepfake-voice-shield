"""Conversation Analyst: how the caller talks (timing, script, pressure, AI disclosure).

The score comes from rules (vshield/signals/behavior.py). With an LLM configured it also extracts cues from the latest
caller turn. Cues are advisory (never scored) and each must quote the transcript word for word, or it is dropped.
"""
from __future__ import annotations

import json
import re

from langchain_core.runnables import RunnableConfig

from ..llm import ask_json, get_llm
from ..state import CallState
from ..tools import analyze_conversation
from .common import first_turn, is_off, newest, note

NAME = "Conversation Analyst"
CUE_TYPES = ["pressure", "scripted_negotiation", "verification_redirect", "ai_disclosure", "evasion"]
SYSTEM = (
    "You are the Conversation Analyst in a telecom Customer Care fraud-prevention co-pilot. You read the transcript of a "
    "live call between a care agent and a caller. Find at most 3 cues in the LATEST caller turn only, of these types: "
    f"{', '.join(CUE_TYPES)}. Each cue must include an exact quote copied word for word from the latest caller turn. "
    "You do not decide whether the caller is a fraudster; another component does that. If there is no cue, return an "
    'empty list. Answer with JSON only: {"cues": [{"type": "...", "quote": "...", "why": "..."}]}'
)


def _norm(s: str) -> str:
    return " ".join(re.sub(r"[^a-z0-9' ]", " ", s.lower()).split())


def llm_cues(state: CallState, config: RunnableConfig | None) -> tuple[list[dict], list[dict]]:
    """(cues that passed the quote check, trace lines)."""
    llm, turn = get_llm(config), newest(state)
    if llm is None or not turn or turn["speaker"] != "caller":
        return [], []
    recent = [f"{t['speaker']}: {t['text']}" for t in state["turns"][-6:]]
    out, err = ask_json(llm, SYSTEM, json.dumps({"recent_transcript": recent, "latest_caller_turn": turn["text"]}),
                        config)
    if out is None:
        return [], [note(state, NAME, f"{err}: rules only", "llm")]
    kept, dropped = [], 0
    for c in (out.get("cues") or [])[:3]:
        if not isinstance(c, dict):
            continue
        quote = str(c.get("quote", ""))
        if c.get("type") in CUE_TYPES and quote and _norm(quote) in _norm(turn["text"]):
            kept.append({"turn": turn["idx"], "type": c["type"], "quote": quote, "why": str(c.get("why", ""))[:200]})
        else:
            dropped += 1
    lines = [note(state, NAME, f"LLM cue (advisory) {c['type'].replace('_', ' ')}: \"{c['quote']}\"", "llm")
             for c in kept]
    if dropped:
        lines.append(note(state, NAME, f"Dropped {dropped} LLM cue(s) that did not quote the transcript", "llm"))
    return kept, lines


def conversation_analyst(state: CallState, config: RunnableConfig) -> dict:
    if is_off(state, "conversation_analyst"):
        return {"trace": [note(state, NAME, "Switched off: no conversation evidence", "off")]} \
            if first_turn(state) else {}
    bh = analyze_conversation.invoke({"turns": state["turns"]})
    out: dict = {"signals": {"behavior": bh}}
    turn, trace = newest(state), []
    before = (state.get("signals") or {}).get("behavior") or {}
    if bh["available"] and turn and turn["speaker"] == "caller":
        changed = round(bh["score"], 2) != round(before.get("score", -1), 2) or not before.get("available")
        if bh["details"].get("ai_disclosed") and not before.get("details", {}).get("ai_disclosed"):
            trace.append(note(state, NAME, "Caller says it is an AI assistant: hand to the Concierge", "action"))
        elif changed and not bh["reasons"][0].startswith("Gathering"):
            trace.append(note(state, NAME, f"Behaviour {bh['score']:.0%} bot-like: {bh['reasons'][0]}",
                              "alert" if bh["score"] > 0.6 else "info"))
    cues, lines = llm_cues(state, config)
    if cues:
        out["llm_cues"] = cues
    if trace or lines:
        out["trace"] = trace + lines
    return out
