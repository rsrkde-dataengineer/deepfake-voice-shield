"""Risk Arbiter: one risk %, verdict and action from all the evidence. Deliberately rules, not an LLM.

It calls the verified fusion engine (vshield/fusion.py) exactly as the dashboard does, so the agent team reproduces the
seven verified outcomes turn for turn (tests/test_agents.py). Signals of switched-off agents are left out.
"""
from __future__ import annotations

from ..registry import SIGNAL_OWNER
from ..state import CallState
from ..tools import fuse_risk
from .common import is_off, note, previous_decision

NAME = "Risk Arbiter"


def risk_arbiter(state: CallState) -> dict:
    off = set(state.get("disabled") or [])
    signals = {k: v for k, v in (state.get("signals") or {}).items() if v and SIGNAL_OWNER.get(k) not in off}
    checks = state.get("checks") or {}
    d = fuse_risk.invoke({
        "signals": signals,
        "high_risk_request": (state.get("pre_call") or {}).get("high_risk_request", False),
        "liveness_passed": bool(checks.get("liveness_passed")) and not is_off(state, "verifier"),
        "consent_approved": bool((state.get("consent") or {}).get("approved")),
    })
    d["signals"] = signals
    before = previous_decision(state)
    out: dict = {"decision": d}
    if (round(d["risk"]), d["action"], d["verdict"]) != (round(before.get("risk", -1)), before.get("action"),
                                                          before.get("verdict")):
        kind = {"ESCALATE": "alert", "STEP_UP": "alert"}.get(d["action"], "info")
        out["trace"] = [note(state, NAME, f"Risk {d['risk']:.0f}% · {d['action']} · {d['verdict']}", kind,
                             risk=d["risk"], action=d["action"])]
    return out
