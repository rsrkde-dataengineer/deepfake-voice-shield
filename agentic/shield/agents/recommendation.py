"""Recommendation Agent: tells the care agent the story, the spoof results, where Shield decided and the next step,
and builds the handoff.

The next step comes from the decision table (policy.py). With an LLM configured (SHIELD_LLM) the LLM writes the
story; the story is checked before anyone sees it and replaced by the template if it fails. The LLM never decides.
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone

from langchain_core.runnables import RunnableConfig

from .. import policy
from ..ivr import IVR_TYPES
from ..llm import ask_json, get_llm
from ..policy import CHECK, decide
from ..state import ScreenState
from .orchestrator import step

NAME = "Recommendation Agent"
BANNED = ["hang up", "disconnect", "end the call", "terminate the call", "block the caller"]
SYSTEM = (
    "You are the Recommendation Agent in a telecom Customer Care fraud-prevention co-pilot. A care agent is about to "
    "take a call. Write the story for them in at most three short sentences: who is calling and why, what the voice "
    "checks found, and the next step. You MUST use the decision you are given exactly: include the action word "
    "{action} and do not change, soften or add to the next step. Never say the caller is verified unless the action "
    "is PROCEED. Never suggest hanging up. Answer with JSON only: {{\"story\": \"...\"}}"
)


def template_story(state: ScreenState, d: dict) -> str:
    ivr, name = state["ivr"], (state.get("account") or {}).get("name", "this account")
    last = (state.get("checks") or [{}])[-1]
    said = (last.get("transcript") or ivr.get("transcript", "")).strip()
    first = f'Caller pressed {ivr["option"]} ({ivr["option_name"]}) on {name}\'s account'
    first += f' and said: "{said[:180]}{"..." if len(said) > 180 else ""}".' if said else "."
    found = []
    if last.get("spoof") is not None:
        found.append(f'spoof probability {last["spoof"]:.0%}')
    if last.get("similarity") is not None:
        found.append(f'voiceprint {last["similarity"]:.2f}')
    checks = f'Voice checks: {", ".join(found)}. Result: {d["label"]}.' if found else ""
    where = f'Decided {policy.WHERE[d["where"]]}.' if d.get("where") and d["action"] != "CHECKING" else ""
    return " ".join(x for x in [first, checks, where, f'{d["action"]}: {d["next_step"]}'] if x)


def check_story(story: str, d: dict) -> str:
    """Empty string if the LLM story is safe to show, else why it was rejected."""
    low = story.lower()
    if not story or len(story) > 700:
        return "empty or too long"
    if d["action"] not in story:
        return f"does not state the action {d['action']}"
    if "verified" in low.replace("not verified", "").replace("unverified", "") and d["action"] != "PROCEED":
        return "claims the caller is verified"
    if any(b in low for b in BANNED):
        return "suggests ending the call"
    return ""


def llm_story(state: ScreenState, d: dict, config: RunnableConfig | None) -> tuple[str | None, str]:
    llm = get_llm(config)
    if llm is None:
        return None, ""
    facts = {"account_holder": (state.get("account") or {}).get("name"), "ivr_option": state["ivr"]["option_name"],
             "caller_said": state["ivr"].get("transcript", ""), "evidence": d["evidence"],
             "decision": {"action": d["action"], "outcome": d["label"], "next_step": d["next_step"]}}
    out, err = ask_json(llm, SYSTEM.format(action=d["action"]), json.dumps(facts), config)
    if out is None:
        return None, f"{err}: template used"
    story = str(out.get("story", "")).strip()
    why = check_story(story, d)
    return (None, f"LLM story rejected ({why}): template used") if why else (story, "")


def check_lines(checks: list[dict]) -> list[str]:
    """One block per check: where it ran, how much speech, what the agents found."""
    lines = []
    for c in checks:
        head = f"{CHECK[c['where']]}, {c['seconds']:.0f} s of speech"
        found = policy.evidence(c["spoof"], c["similarity"], c["outcome"], c["seconds"])
        if c["where"] == "ivr" and c["outcome"] in policy.NOT_SURE:
            found.append("Not sure in the IVR: listen longer with the agent")
        lines += [f"{head}: {found[0]}"] + [f"  {e}" for e in found[1:]]
    return lines


def handoff_card(state: ScreenState, d: dict, story: str) -> str:
    ivr, acct = state["ivr"], state.get("account") or {}
    lines = [f"### Shield handoff: {d['action']} - {d['label']}",
             f"**Account:** {acct.get('name', '?')} ({ivr['account_id']}) · **Caller ID:** {ivr['ani'] or '-'} · "
             f"**IVR option:** {ivr['option']} {ivr['option_name']} · **IVR:** {IVR_TYPES[ivr['ivr_type']]}"]
    if d.get("path"):
        lines += ["", f"**Where Shield decided:** path {d['path']} · {policy.PATHS[d['path']]}"]
    if d.get("route"):
        lines += ["", f"**Route:** {d['route']}"]
    lines += ["", f"**Story:** {story}", "", "**Voice checks**"]
    lines += [("    - " if e.startswith("  ") else "- ") + e.strip() for e in check_lines(state.get("checks") or [])] or [
        "- Not screened" if d["action"] == "STANDARD" else "- Waiting for the first 15 s with the agent"]
    lines += ["", f"**Next step:** {d['next_step']}", "",
              f"**On transfer:** {'verified - the next agent does not re-verify' if d['verified'] else 'not verified - the next agent follows the next step above'}"]
    return "\n".join(lines)


def trust_token(state: ScreenState, d: dict) -> dict:
    """Travels with the call on transfer, so a verified caller is not asked to verify again."""
    now = datetime.now(timezone.utc).replace(microsecond=0)
    last = (state.get("checks") or [{}])[-1]
    body = {"account_id": state["ivr"]["account_id"], "outcome": d["outcome"], "action": d["action"],
            "verified": d["verified"], "decided": d.get("where"), "path": d.get("path"),
            "spoof_probability": last.get("spoof"), "voice_similarity": last.get("similarity"),
            "issued_at": now.isoformat(), "valid_for_minutes": 60}
    body["token_id"] = hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest()[:16]
    return body


def final_decision(state: ScreenState) -> dict:
    """The last finished check decides (the agent check only runs after a voice IVR when the IVR check was not sure)."""
    info, checks, check = state["ivr"], state.get("checks") or [], state.get("check") or {}
    if not info["screened"]:
        return decide(None, None, screened=False)
    if check.get("pending"):
        d = decide(None, None, key="CHECKING")
        where = "agent"
    else:
        last = checks[-1]
        d = decide(last["spoof"], last["similarity"], last.get("transcript", ""), seconds=last["seconds"],
                   key=last["outcome"])
        where = last["where"]
    d["where"] = where
    d["path"] = "B" if check.get("pending") and not checks else "C" if check.get("pending") else policy.path_of(checks)
    d["route"] = policy.ROUTES.get((where, d["action"]), "")
    d["evidence"] = check_lines(checks) or d["evidence"]
    return d


def recommendation_agent(state: ScreenState, config: RunnableConfig) -> dict:
    d = final_decision(state)
    story, note = llm_story(state, d, config)
    source = "LLM (checked)" if story else "template"
    story = story or template_story(state, d)
    trace = [step(NAME, f"{d['action']} - {d['label']}. {d['next_step']}",
                  {"PROCEED": "ok", "STANDARD": "info", "CHECKING": "info"}.get(d["action"], "alert"))]
    if note:
        trace.append(step(NAME, note, "llm"))
    return {"decision": d, "trace": trace,
            "recommendation": {"story": story, "story_source": source, "card": handoff_card(state, d, story),
                               "trust_token": trust_token(state, d)}}
