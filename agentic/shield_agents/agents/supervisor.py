"""Call Guardian (Supervisor): the next best action, within what the Risk Arbiter allows.

The policy (tools.plan_next_check + tools.policy_action) always produces an answer. With an LLM configured, the LLM may
choose a different action from the Arbiter's allowed list and phrase the one-line hint for the care agent. Anything
outside the list, or any hint that claims verification it does not have, is rejected and the policy answer is used.
"""
from __future__ import annotations

import json

from langchain_core.runnables import RunnableConfig

from ..llm import ask_json, get_llm
from ..registry import NEXT_ACTIONS
from ..state import CallState
from ..tools import action_label, allowed_actions, plan_next_check, policy_action
from .common import is_off, newest, note

NAME = "Call Guardian"
BANNED = ["hang up", "hang-up", "disconnect", "refuse", "close the account", "cancel the account"]
SYSTEM = (
    "You are the Call Guardian supervisor in a telecom Customer Care fraud-prevention co-pilot. A deterministic Risk "
    "Arbiter has already decided the risk and which next actions are allowed. Choose exactly one action from ALLOWED "
    "and write a hint of at most 25 words that the human care agent reads on screen during the call. Plain, calm "
    "language. Never say the caller is verified unless the action is proceed_verified. Never suggest hanging up, "
    "refusing service or changing the account. Answer with JSON only: "
    '{"action": "<one of ALLOWED>", "hint": "<text>"}'
)


def _validate(out: dict, allowed: list[str]) -> str:
    """Why the LLM answer is rejected, or '' if it is acceptable."""
    action, hint = out.get("action"), out.get("hint")
    if action not in allowed:
        return f"action '{action}' is not on the allowed list"
    if not isinstance(hint, str) or not 3 <= len(hint) <= 300:
        return "hint missing or too long"
    low = hint.lower()
    if any(b in low for b in BANNED):
        return "hint suggests a forbidden action"
    if "verified" in low.replace("unverified", "").replace("not verified", "") and action != "proceed_verified":
        return "hint claims verification"
    return ""


def supervisor(state: CallState, config: RunnableConfig) -> dict:
    d, turns, checks = state["decision"], state.get("turns") or [], state.get("checks") or {}
    consent = bool((state.get("consent") or {}).get("approved"))
    last = newest(state)
    pending = bool(last and (last.get("challenge") or last.get("question")))
    check = None if is_off(state, "supervisor") else plan_next_check.invoke({
        "call": state["call"], "account": state["account"], "decision": d, "turns": turns,
        "liveness": checks.get("liveness", []), "identity_results": checks.get("identity", [])})
    allowed = allowed_actions(d, pending, consent)
    action = policy_action(d, check, pending, consent)
    hint = check["agent_script"] if check else \
        "Waiting for the caller's answer to the check." if action == "keep_listening" and pending else d["action_text"]
    source, trace = "policy", []

    prev = state.get("suggestion") or {}
    llm = None if is_off(state, "supervisor") else get_llm(config)
    situation = (d["action"], d.get("pattern"), (check or {}).get("type"), pending)
    if llm is not None and d["action"] != "PROCEED" and situation != tuple(prev.get("situation") or ()):
        ask = {"risk": d["risk"], "verdict": d["verdict"], "arbiter_action": d["action"], "reasons": d["reasons"],
               "policy_check": (check or {}).get("agent_script"),
               "recent_transcript": [f"{t['speaker']}: {t['text']}" for t in turns[-4:]],
               "ALLOWED": {k: NEXT_ACTIONS[k][0] for k in allowed}}
        out, err = ask_json(llm, SYSTEM, json.dumps(ask), config)
        why = err or _validate(out, allowed)
        if why:
            trace.append(note(state, NAME, f"LLM suggestion rejected ({why}): policy used", "llm"))
        else:
            action, hint, source = out["action"], out["hint"].strip(), "llm"
    elif source == "policy" and prev.get("source") == "llm" and situation == tuple(prev.get("situation") or ()):
        action, hint, source = prev["action"], prev["hint"], "llm"          # same situation: keep the LLM's wording

    suggestion = {"action": action, "label": action_label(action), "approval": NEXT_ACTIONS[action][1], "hint": hint,
                  "source": source, "allowed": allowed, "check": check, "situation": list(situation)}
    if (action, hint) != (prev.get("action"), prev.get("hint")):
        trace.append(note(state, NAME, f"Next: {action_label(action)} ({NEXT_ACTIONS[action][1].lower()}). "
                                       f"Hint: {hint}", "llm" if source == "llm" else "action"))
    snapshot = {"turn_idx": d_turn(state), "speaker": last["speaker"] if last else "ivr", "risk": d["risk"],
                "verdict": d["verdict"], "action": d["action"], "action_text": d["action_text"],
                "reasons": d["reasons"], "pattern": d.get("pattern"), "signals": d["signals"], "check": check,
                "next_action": action, "hint": hint, "hint_source": source,
                "liveness": checks.get("liveness", []), "identity": checks.get("identity", [])}
    return {"suggestion": suggestion, "history": [snapshot], **({"trace": trace} if trace else {})}


def d_turn(state: CallState) -> int:
    return len(state.get("turns") or []) - 1
