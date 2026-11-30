"""IVR intake + Orchestrator. The orchestrator is rules, not an LLM: it decides which agent runs next.

    ivr_intake -> orchestrator -> synthetic -> orchestrator -> [similarity -> orchestrator] -> recommendation
"""
from __future__ import annotations

from vshield.session import DATA, load_accounts, load_call

from .. import ivr, models
from ..policy import needs_similarity
from ..state import ScreenState


def step(agent: str, text: str, kind: str = "info") -> dict:
    return {"agent": agent, "text": text, "kind": kind}


def ivr_intake(state: ScreenState) -> dict:
    """The IVR API layer: which option, is it screened, the 15-second sample and its transcript."""
    accounts = load_accounts()
    if state.get("call_id"):                                  # demo: replay a recorded call
        call = load_call(state["call_id"])
        option = ivr.option_for(call["telecom"]["ivr_intent"])
        sample = models.stored_scores(call["call_id"])
        info = {"account_id": call["account_id"], "option": option, "ani": call["telecom"]["ani"],
                "sample_seconds": sample["seconds"], "transcript": sample["transcript"], "live": False,
                "title": call["title"]}
    else:                                                     # live: a request from the IVR (api.py)
        req = state["request"]
        option = int(req.get("option", 7))
        info = {"account_id": req["account_id"], "option": option, "ani": req.get("ani", ""),
                "sample_seconds": ivr.SAMPLE_SECONDS, "transcript": req.get("transcript", ""), "live": True,
                "audio_path": req["audio_path"], "title": f"Live call for {req['account_id']}"}
    account = accounts.get(info["account_id"], {})
    info |= {"option_name": ivr.MENU.get(option, ("Other", set()))[0], "screened": ivr.is_screened(option)}
    msg = (f"Caller {info['ani'] or '(no caller ID)'} pressed {option} ({info['option_name']}); "
           f"account {info['account_id']} ({account.get('name', 'unknown')}). ")
    msg += (f"Collected a {info['sample_seconds']:.0f}-second voice sample." if info["screened"]
            else "This option is not screened in the pilot.")
    return {"ivr": info, "account": account, "trace": [step("IVR API", msg)]}


def orchestrator(state: ScreenState) -> dict:
    """Pick the next agent from what is known so far."""
    if not state["ivr"]["screened"]:
        nxt, why = "recommendation", "Option not screened: straight to the Recommendation Agent"
    elif "synthetic" not in state:
        nxt, why = "synthetic", "First question: is this a real human voice? -> Synthetic Voice Agent"
    elif "similarity" not in state:
        p = state["synthetic"]["spoof_probability"]
        if needs_similarity(p):
            nxt, why = "similarity", (f"Spoof {p:.0%}: not clearly AI, so check whose voice it is -> Similarity Agent")
        else:
            nxt, why = "recommendation", (f"Spoof {p:.0%}: clearly AI. Similarity check not needed "
                                          "-> Recommendation Agent")
    else:
        nxt, why = "recommendation", "All evidence in -> Recommendation Agent"
    return {"next": nxt, "trace": [step("Orchestrator", why, "route")]}


def route(state: ScreenState) -> str:
    return state["next"]


def voiceprint_path(state: ScreenState) -> str | None:
    vp = (state.get("account") or {}).get("voiceprint")
    return str(DATA / vp) if vp else None
