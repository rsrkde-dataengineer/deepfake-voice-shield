"""Scribe: the handoff card, the trust token for transfers and, for escalated calls, the fraud referral.

The template card (vshield/handoff.py) is always produced. With an LLM configured, a three-sentence summary is added
if it states the same risk % and is consistent with the action; otherwise it is rejected.
"""
from __future__ import annotations

import json

from langchain_core.runnables import RunnableConfig

from ..llm import ask_json, get_llm
from ..state import CallState
from ..tools import file_fraud_referral, is_verified, write_handoff_card
from .common import is_off, note

NAME = "Scribe"
MUST_MENTION = {"PROCEED": ["proceed", "verified"], "STEP_UP": ["check", "verif", "confirm"],
                "ESCALATE": ["fraud"], "AUTHORIZED_AGENT": ["assistant"]}
SYSTEM = (
    "You are the Scribe in a telecom Customer Care fraud-prevention co-pilot. Write a summary of at most three "
    "sentences for the agent who receives this call on transfer. Use only the facts given. State the fraud risk as the "
    "exact percentage given and say what the receiving agent should do. Answer with JSON only: "
    '{"summary": "<text>"}'
)


def _template_summary(final: dict) -> str:
    return f"{final['verdict']} at {final['risk']:.0f}% fraud risk. {final['action_text']}"


def _llm_summary(state: CallState, final: dict, config: RunnableConfig | None) -> tuple[str | None, str]:
    llm = get_llm(config)
    if llm is None:
        return None, ""
    facts = {"risk_percent": f"{final['risk']:.0f}%", "verdict": final["verdict"], "action": final["action"],
             "what_to_do": final["action_text"], "reasons": final["reasons"],
             "checks": [r["verdict"] for r in final.get("liveness", []) + final.get("identity", [])],
             "request": state["call"]["telecom"].get("ivr_intent", "").replace("_", " ")}
    out, err = ask_json(llm, SYSTEM, json.dumps(facts), config)
    if out is None:
        return None, err
    text = str(out.get("summary", "")).strip()
    low = text.lower()
    if f"{final['risk']:.0f}%" not in text:
        return None, "summary does not state the exact risk"
    if not any(w in low for w in MUST_MENTION[final["action"]]) or len(text) > 600:
        return None, "summary does not match the action"
    if final["action"] != "PROCEED" and "no re-verification" in low:
        return None, "summary waives re-verification for an unverified caller"
    return text, ""


def scribe(state: CallState, config: RunnableConfig) -> dict:
    final, call = state["history"][-1], state["call"]
    if is_off(state, "scribe"):
        return {"handoff": {"card": None, "summary": None, "trust_token": None, "referral": None},
                "trace": [note(state, NAME, "Switched off: no handoff card, the receiving agent re-verifies "
                                            "(60-90 s per transfer)", "off")]}
    card = write_handoff_card.invoke({"call": call, "account": state["account"], "final": final,
                                      "history": state["history"]})
    verified = is_verified(final)
    token = {"call_id": call["call_id"], "verified": verified, "risk": round(final["risk"]), "verdict": final["verdict"],
             "action": final["action"], "issued_by": "Shield Scribe",
             "note": "Attached to the transfer (CTI attached data); signed in production"}
    referral = file_fraud_referral.invoke({"call": call, "account": state["account"], "final": final}) \
        if final["action"] == "ESCALATE" else None
    summary, why = _llm_summary(state, final, config)
    trace = [note(state, NAME, "Handoff card written; trust token: " + (
        "VERIFIED, no re-verification on transfer" if verified else "NOT verified"), "action")]
    if referral:
        trace.append(note(state, NAME, "Fraud referral filed with the evidence", "action"))
    if why:
        trace.append(note(state, NAME, f"LLM summary rejected ({why}): template used", "llm"))
    elif summary:
        trace.append(note(state, NAME, f"LLM summary: {summary}", "llm"))
    return {"handoff": {"card": card, "summary": summary or _template_summary(final),
                        "summary_source": "llm" if summary else "template", "trust_token": token,
                        "referral": referral},
            "trace": trace}
