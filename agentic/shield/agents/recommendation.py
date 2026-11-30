"""Recommendation Agent: tells the care agent the story, the spoof results and the next step, and builds the handoff.

The next step comes from the decision table (policy.py). With an LLM configured (SHIELD_LLM) the LLM writes the
story; the story is checked before anyone sees it and replaced by the template if it fails. The LLM never decides.
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone

from langchain_core.runnables import RunnableConfig

from ..llm import ask_json, get_llm
from ..policy import decide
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
    said = ivr.get("transcript", "").strip()
    first = f'Caller pressed {ivr["option"]} ({ivr["option_name"]}) on {name}\'s account'
    first += f' and said: "{said[:180]}{"..." if len(said) > 180 else ""}".' if said else "."
    syn, sim = state.get("synthetic") or {}, state.get("similarity") or {}
    found = []
    if syn:
        found.append(f'spoof probability {syn["spoof_probability"]:.0%} ({syn["verdict"]})')
    if sim.get("voice_similarity") is not None:
        found.append(f'voiceprint {sim["voice_similarity"]:.2f} ({sim["verdict"]})')
    checks = f'Voice checks: {", ".join(found)}. Result: {d["label"]}.' if found else ""
    return " ".join(x for x in [first, checks, f'{d["action"]}: {d["next_step"]}'] if x)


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


def handoff_card(state: ScreenState, d: dict, story: str) -> str:
    ivr, acct = state["ivr"], state.get("account") or {}
    lines = [f"### Shield handoff: {d['action']} - {d['label']}",
             f"**Account:** {acct.get('name', '?')} ({ivr['account_id']}) · **Caller ID:** {ivr['ani'] or '-'} · "
             f"**IVR option:** {ivr['option']} {ivr['option_name']}",
             "", f"**Story:** {story}", "", "**Voice checks**"]
    lines += [f"- {e}" for e in d["evidence"]] or ["- Not screened"]
    lines += ["", f"**Next step:** {d['next_step']}", "",
              f"**On transfer:** {'verified - the next agent does not re-verify' if d['verified'] else 'not verified - the next agent follows the next step above'}"]
    return "\n".join(lines)


def trust_token(state: ScreenState, d: dict) -> dict:
    """Travels with the call on transfer, so a verified caller is not asked to verify again."""
    now = datetime.now(timezone.utc).replace(microsecond=0)
    body = {"account_id": state["ivr"]["account_id"], "outcome": d["outcome"], "action": d["action"],
            "verified": d["verified"], "spoof_probability": (state.get("synthetic") or {}).get("spoof_probability"),
            "voice_similarity": (state.get("similarity") or {}).get("voice_similarity"),
            "issued_at": now.isoformat(), "valid_for_minutes": 60}
    body["token_id"] = hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest()[:16]
    return body


def recommendation_agent(state: ScreenState, config: RunnableConfig) -> dict:
    syn, sim = state.get("synthetic") or {}, state.get("similarity") or {}
    d = decide(syn.get("spoof_probability"), sim.get("voice_similarity"), state["ivr"].get("transcript", ""),
               screened=state["ivr"]["screened"])
    story, note = llm_story(state, d, config)
    source = "LLM (checked)" if story else "template"
    story = story or template_story(state, d)
    trace = [step(NAME, f"{d['action']} - {d['label']}. {d['next_step']}",
                  {"PROCEED": "ok", "STANDARD": "info"}.get(d["action"], "alert"))]
    if note:
        trace.append(step(NAME, note, "llm"))
    return {"decision": d, "trace": trace,
            "recommendation": {"story": story, "story_source": source, "card": handoff_card(state, d, story),
                               "trust_token": trust_token(state, d)}}
