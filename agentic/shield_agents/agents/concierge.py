"""Concierge: a supervised front door for AI assistants that say what they are.

Once the Risk Arbiter has routed the call to the authorised-agent path, the Concierge asks the account holder to approve
the assistant on their phone and records the scope. Consent counts only if the Concierge asked for it.
"""
from __future__ import annotations

from ..state import CallState
from ..tools import send_consent_request
from .common import first_turn, is_off, newest, note, previous_decision

NAME = "Concierge"
SCOPE = "Account information only; credits, SIM and account changes still need the customer"


def concierge(state: CallState) -> dict:
    if is_off(state, "concierge"):
        return {"consent": {"requested": False, "approved": False},
                **({"trace": [note(state, NAME, "Switched off: no consent flow for AI assistants", "off")]}
                   if first_turn(state) else {})}
    consent = dict(state.get("consent") or {"requested": False, "approved": False})
    trace = []
    if not consent["requested"] and previous_decision(state).get("action") == "AUTHORIZED_AGENT":
        said = next((t["text"] for t in reversed(state["turns"]) if t["speaker"] == "caller"), "")
        send_consent_request.invoke({"account_id": state["call"]["account_id"], "assistant_said": said})
        consent.update(requested=True, requested_at=newest(state)["idx"])
        trace.append(note(state, NAME, "Consent request sent to the account holder's phone on file", "action"))
    if consent["requested"] and not consent["approved"] and \
            any(t.get("event") == "consent_approved" for t in state["turns"][consent["requested_at"]:]):
        consent.update(approved=True, scope=SCOPE)
        trace.append(note(state, NAME, f"Customer approved the assistant. Scope: {SCOPE}", "info"))
    return {"consent": consent, **({"trace": trace} if trace else {})}
