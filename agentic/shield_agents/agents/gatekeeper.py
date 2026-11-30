"""Gatekeeper: sets the starting risk and the route while the call is still in the IVR."""
from __future__ import annotations

from vshield.signals.context import HIGH_RISK_INTENTS

from ..state import CallState
from ..tools import check_account_risk, check_caller_line
from .common import is_off, note

NAME = "Gatekeeper"


def gatekeeper(state: CallState) -> dict:
    call, account = state["call"], state["account"]
    if is_off(state, "gatekeeper"):
        return {"pre_call": {"high_risk_request": False, "route": "Standard queue"},
                "trace": [note(state, NAME, "Switched off: no caller-line or account evidence", "off")]}
    telecom = call["telecom"]
    line = check_caller_line.invoke({"telecom": telecom, "account": account})
    acct = check_account_risk.invoke({"account": account, "telecom": telecom})
    intent = telecom.get("ivr_intent", "")
    high_risk = intent in HIGH_RISK_INTENTS
    risky_line = line["score"] >= 0.5
    route = "Fraud-trained queue" if high_risk or risky_line else "Standard queue"
    msgs = [note(state, NAME, f"IVR intent: {intent.replace('_', ' ')}; caller line {line['score']:.0%} risky: "
                              f"{line['reasons'][0]}", "alert" if risky_line else "info"),
            note(state, NAME, f"Account context: {acct['reasons'][0]}", "alert" if acct["score"] >= 0.5 else "info")]
    if high_risk:
        msgs.append(note(state, NAME, f"High-risk request ({HIGH_RISK_INTENTS[intent]}): a liveness check is required "
                                      "before it can proceed", "alert"))
    msgs.append(note(state, NAME, f"Route: {route}", "action"))
    return {"signals": {"telecom": line, "account": acct},
            "pre_call": {"high_risk_request": high_risk, "route": route, "intent": intent},
            "trace": msgs}
