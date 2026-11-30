"""Verifier: scores the checks (liveness phrase, account-history question, the owner's tap on the phone on file).

Counterfactual mode (used when agents are switched off): a check counts only if Shield itself had asked for that kind of
check before it happened. The replayed calls were recorded with the full team, so without this rule a switched-off
agent would still get credit for checks it never suggested. Answers are never invented: unrequested checks are dropped.
"""
from __future__ import annotations

from ..state import CallState
from ..tools import evaluate_checks
from .common import first_turn, is_off, newest, note

NAME = "Verifier"
PHONE = {"owner_denied", "owner_approved"}


def requested_turns(state: CallState) -> list[dict]:
    """The turns with only the checks Shield asked for (see the module note)."""
    history, out = state.get("history") or [], []
    for t in state["turns"]:
        before = [h for h in history if h["turn_idx"] < t["idx"]]
        last_check = next((h["check"]["type"] for h in reversed(before) if h.get("check")), None)
        last_action = before[-1]["action"] if before else None
        t = dict(t)
        if t.get("challenge") and last_check != "phrase_repeat":
            t["challenge"] = None
        if t.get("question") and last_check != "record_question":
            t["question"] = None
        if t.get("event") in PHONE and last_action not in ("STEP_UP", "ESCALATE"):
            t["event"] = None
        out.append(t)
    return out


def verifier(state: CallState) -> dict:
    if is_off(state, "verifier"):
        return {"trace": [note(state, NAME, "Switched off: checks are not scored", "off")]} if first_turn(state) else {}
    turns = requested_turns(state) if state.get("counterfactual") else state["turns"]
    r = evaluate_checks.invoke({"turns": turns, "account": state["account"]})
    signals = {k: v for k, v in (("challenge", r["challenge"]), ("identity", r["identity_signal"])) if v}
    before = state.get("checks") or {}
    trace = []
    for kind, label in (("liveness", "Liveness phrase"), ("identity", "Identity check")):
        for res in r[kind][len(before.get(kind, [])):]:            # results that are new on this turn
            trace.append(note(state, NAME, f"{label}: {res['verdict']}", "info" if res["passed"] else "alert"))
    raw, kept = newest(state), turns[-1] if turns else None
    if state.get("counterfactual") and raw and kept and any(
            raw.get(k) and not kept.get(k) for k in ("challenge", "question", "event")):
        trace.append(note(state, NAME, "Check not counted: Shield had not asked for it (counterfactual)", "off"))
    out = {"checks": {"liveness": r["liveness"], "identity": r["identity"], "liveness_passed": r["liveness_passed"]}}
    if signals:
        out["signals"] = signals
    if trace:
        out["trace"] = trace
    return out
