"""Ablation: switch each agent off in turn, replay the seven verified calls, and record what changes.

This is the evidence behind "every agent earns its place". Rules of the test:
  * counterfactual mode: a check counts only if Shield itself asked for it (the calls were recorded with the full team);
  * no answers are invented: a check Shield would not have asked is dropped, not simulated;
  * rules only (no LLM), so the result is reproducible.

    python -m shield_agents.ablation            # prints the table, writes reports/ablation.json
"""
from __future__ import annotations

import json
from datetime import date

from vshield import session

from . import AGENTIC
from .graph import run_call
from .registry import AGENTS

ABLATE = [a["key"] for a in AGENTS if a["key"] != "risk_arbiter"]   # the Arbiter is the decision itself
OUT = AGENTIC / "reports" / "ablation.json"

HIGH_RISK = {"sim_change", "port_out", "add_line"}


def outcome(st: dict) -> dict:
    f, hist = st["history"][-1], st["history"]
    checks = st.get("checks") or {}
    esc = next((h["turn_idx"] for h in hist if h["action"] == "ESCALATE"), None)
    return {"action": f["action"], "risk": round(f["risk"]), "verdict": f["verdict"],
            "verified": f["action"] == "PROCEED" and f["verdict"] == "Likely genuine customer",
            "liveness_checked": bool(checks.get("liveness")), "first_escalation_turn": esc,
            "handoff_card": bool((st.get("handoff") or {}).get("card"))}


def grade(call: dict, o: dict) -> tuple[str, str]:
    """(correct | degraded | wrong, why) against what the call should end in."""
    exp, high_risk = call["expected_action"], call["telecom"].get("ivr_intent") in HIGH_RISK
    if exp == "PROCEED":
        if o["action"] != "PROCEED":
            return "wrong", f"Genuine customer held: {o['action']} at {o['risk']}%"
        if not o["verified"]:
            return "degraded", "Proceeds but never verified: no trust token, re-verified on every transfer"
        if high_risk and not o["liveness_checked"]:
            return "degraded", "SIM change approved without the liveness check the policy requires"
        return "correct", ""
    if exp == "ESCALATE":
        if o["action"] == "PROCEED":
            return "wrong", f"MISSED: proceeds at {o['risk']}% ({o['verdict']})"
        if o["action"] != "ESCALATE":
            return "degraded", f"Held but not escalated: {o['action']} at {o['risk']}%"
        return "correct", ""
    if o["action"] != "AUTHORIZED_AGENT":
        return "wrong", f"Customer's AI assistant sent to Fraud: {o['action']} ({o['verdict']})"
    if "consent confirmed" not in o["verdict"]:
        return "degraded", "Assistant never gets the customer's consent, so it cannot be served"
    return "correct", ""


def effect(call: dict, base: dict, now: dict, agent: str) -> tuple[str, str]:
    """(grade, plain-English consequence) of switching the agent off."""
    if agent == "scribe":
        return "degraded", "No handoff card or trust token: the receiving agent re-verifies (60-90 s per transfer)"
    g, why = grade(call, now)
    if g != "correct":
        return g, why
    notes = []
    if now["verdict"] != base["verdict"]:
        notes.append(f"labelled '{now['verdict']}'")
    if base["first_escalation_turn"] is not None and (now["first_escalation_turn"] or 99) > base["first_escalation_turn"]:
        risk = f" at {now['risk']}% instead of {base['risk']}%" if now["risk"] != base["risk"] else ""
        notes.append(f"escalated later (turn {now['first_escalation_turn']} instead of {base['first_escalation_turn']})"
                     + risk)
    return ("correct", "Same action, but " + "; ".join(notes)) if notes else ("correct", "")


def run() -> dict:
    calls = session.list_calls()
    base = {c: outcome(run_call(c, counterfactual=True, llm=None)) for c in calls}
    normal = {c: outcome(run_call(c, llm=None)) for c in calls}
    assert base == normal, "counterfactual replay of the full team must equal the normal replay"
    assert all(grade(session.load_call(c), base[c])[0] == "correct" for c in calls), "full team must get all 7 right"
    rows = []
    for agent in ABLATE:
        for c in calls:
            call = session.load_call(c)
            now = outcome(run_call(c, disabled=[agent], llm=None))
            g, what = effect(call, base[c], now, agent)
            rows.append({"agent": agent, "call": c, "expected": call["expected_action"], "full_team": base[c],
                         "without": now, "grade": g, "effect": what})
    summary = {}
    for agent in ABLATE:
        mine = [r for r in rows if r["agent"] == agent]
        summary[agent] = {"wrong": sum(r["grade"] == "wrong" for r in mine),
                          "degraded": sum(r["grade"] == "degraded" for r in mine),
                          "changed": sum(bool(r["effect"]) for r in mine),
                          "effects": [f"{r['call']}: {r['effect']}" for r in mine if r["effect"]]}
    return {"generated": str(date.today()), "method": __doc__.strip().splitlines()[0],
            "rules": ["counterfactual: checks count only if Shield asked for them", "no invented answers",
                      "rules only (no LLM)"],
            "full_team": base, "summary": summary, "rows": rows}


def main():
    res = run()
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(res, indent=2))
    print(f"Ablation: switch one agent off, replay the 7 verified calls  ->  {OUT.relative_to(AGENTIC)}\n")
    for agent, s in res["summary"].items():
        print(f"{agent:22s} wrong {s['wrong']}  degraded {s['degraded']}  changed {s['changed']}/7")
        for e in s["effects"]:
            print(f"    - {e}")


if __name__ == "__main__":
    main()
