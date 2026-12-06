"""The two intakes and the Orchestrator. The orchestrator is rules, not an LLM: it decides where Shield listens and which
agent runs next.

    voice IVR:  ivr_intake -> orchestrator -> synthetic -> [similarity] -> decided in the IVR   (path A)
                                                       \\-> not sure -> agent_intake -> agent check (path C)
    keypad IVR: ivr_intake -> orchestrator -> agent_intake -> synthetic -> [similarity] -> decided with the agent (B)
"""
from __future__ import annotations

from vshield.session import DATA, load_accounts, load_call

from .. import ivr, models, policy
from ..policy import CHECK
from ..state import ScreenState


def step(agent: str, text: str, kind: str = "info") -> dict:
    return {"agent": agent, "text": text, "kind": kind}


def go(nxt: str, why: str, **update) -> dict:
    return {"next": nxt, "trace": [step("Orchestrator", why, "route")], **update}


def ivr_intake(state: ScreenState) -> dict:
    """The IVR API layer: option, screened?, IVR type and, for a voice IVR, the caller's answer (the IVR check's sample)."""
    accounts = load_accounts()
    if state.get("call_id"):                                  # demo: replay a recorded call
        cid = state["call_id"]
        call = load_call(cid)
        option = ivr.option_for(call["telecom"]["ivr_intent"])
        ivr_type = state.get("ivr_type") or "voice"
        said = min(state.get("ivr_seconds") or ivr.SAMPLE_SECONDS, models.total_seconds(cid))
        info = {"account_id": call["account_id"], "option": option, "ani": call["telecom"]["ani"], "live": False,
                "ivr_type": ivr_type, "title": call["title"]}
        check = {"where": "ivr", "heard": said, "seconds": round(said, 1), "transcript": ivr.transcript_upto(call, said)}
    else:                                                     # live: a request from the IVR (api.py)
        req = state["request"]
        option, ivr_type = int(req.get("option", 7)), req.get("ivr_type") or "voice"
        info = {"account_id": req["account_id"], "option": option, "ani": req.get("ani", ""), "live": True,
                "ivr_type": ivr_type, "title": f"Live call for {req['account_id']}"}
        check = None
        if ivr_type == "voice":
            seconds = min(models.duration(req["audio_path"]), ivr.SAMPLE_SECONDS)
            check = {"where": "ivr", "heard": seconds, "seconds": seconds, "transcript": req.get("transcript", ""),
                     "paths": [req["audio_path"]]}
    if ivr_type == "keypad":
        check = None                                          # a keypad IVR hears no voice
    account = accounts.get(info["account_id"], {})
    info |= {"option_name": ivr.MENU.get(option, ("Other", set()))[0], "screened": ivr.is_screened(option),
             "transcript": check["transcript"] if check else ""}
    msg = (f"Caller {info['ani'] or '(no caller ID)'} pressed {option} ({info['option_name']}); "
           f"account {info['account_id']} ({account.get('name', 'unknown')}). ")
    if not info["screened"]:
        msg += "This option is not screened in the pilot."
    elif check:
        msg += f"Voice IVR: the caller's answer is {check['seconds']:.0f} s of speech."
    else:
        msg += "Keypad IVR: the caller only pressed keys, so the IVR heard no voice."
    return {"ivr": info, "account": account, "check": check, "synthetic": None, "similarity": None,
            "trace": [step("IVR API", msg)]}


def agent_intake(state: ScreenState) -> dict:
    """The agent check: the call is with a care agent; Shield takes the first 15 s of the caller's speech (audio fork).

    It scores everything heard so far: after a voice IVR, the IVR answer plus the first 15 s with the agent."""
    info, before = state["ivr"], state.get("check")
    heard_before = before["heard"] if before else 0.0
    reset = {"synthetic": None, "similarity": None}
    if state.get("upto") == "ivr":                             # POST /ivr/screen returns now; the agent check comes later
        return {**reset, "check": {"where": "agent", "pending": True},
                "trace": [step("Agent call API", "The call goes to a care agent with a provisional card; Shield will "
                                                 "listen to the first 15 s of the caller's speech")]}
    if not info["live"]:
        cid = state["call_id"]
        heard = min(heard_before + ivr.AGENT_SECONDS, models.total_seconds(cid))
        check = {"where": "agent", "heard": heard_before + ivr.AGENT_SECONDS, "seconds": round(heard, 1),
                 "transcript": ivr.transcript_upto(load_call(cid), heard)}
    else:
        req = state["request"]
        if not req.get("agent_audio_path"):
            return {**reset, "check": {"where": "agent", "pending": True},
                    "trace": [step("Agent call API", "Waiting for the first 15 s of the caller's speech with the "
                                                     "agent")]}
        paths = (before.get("paths", []) if before else []) + [req["agent_audio_path"]]
        heard = heard_before + min(models.duration(req["agent_audio_path"]), ivr.AGENT_SECONDS)
        said = " ".join(x for x in [before["transcript"] if before else "", req.get("agent_transcript", "")] if x)
        check = {"where": "agent", "heard": heard, "seconds": heard, "transcript": said, "paths": paths}
    with_agent = check["seconds"] - (before["seconds"] if before else 0)
    msg = f"The care agent answered. Shield listened to the caller's first {with_agent:.0f} s with the agent"
    msg += f", plus the IVR answer: {check['seconds']:.0f} s in all." if before else "."
    return {**reset, "check": check, "trace": [step("Agent call API", msg)]}


def orchestrator(state: ScreenState) -> dict:
    """Decide where Shield listens and which agent runs next, from what is known so far."""
    info, check = state["ivr"], state.get("check")
    if not info["screened"]:
        return go("recommendation", "Option not screened: straight to the Recommendation Agent")
    if check is None:
        return go("agent_intake", "Keypad IVR: no voice to check in the IVR. Agent check: the first 15 s with "
                                  "the care agent")
    if check.get("pending"):
        return go("recommendation", "The agent check has not heard the caller yet: provisional card (CHECKING)")
    where = policy.WHERE[check["where"]]
    if check["seconds"] < policy.MIN_SPEECH_SECONDS:
        done = {"checks": [{"where": check["where"], "seconds": check["seconds"], "spoof": None, "similarity": None,
                            "outcome": "TOO_SHORT"}]}
        if check["where"] == "ivr":
            return go("agent_intake", f"Only {check['seconds']:.0f} s of speech in the IVR: too little to judge. "
                                      "Listen longer: agent check with the care agent", **done)
        return go("recommendation", f"Only {check['seconds']:.0f} s of speech {where}: too little to judge", **done)
    syn, sim = state.get("synthetic"), state.get("similarity")
    if syn is None:
        return go("synthetic", f"{CHECK[check['where']]}: is this a real human voice? -> Synthetic Voice Agent")
    p = syn["spoof_probability"]
    if sim is None and policy.needs_similarity(p):
        return go("similarity", f"Spoof {p:.0%}: not clearly AI, so check whose voice it is -> Similarity Agent")
    s = (sim or {}).get("voice_similarity")
    key = policy.classify(p, s, check["transcript"])
    done = {"checks": [{"where": check["where"], "seconds": check["seconds"], "spoof": p, "similarity": s,
                        "outcome": key, "transcript": check["transcript"]}]}
    label = policy.OUTCOMES[key][1].split(":")[0].lower()
    if check["where"] == "ivr" and key in policy.NOT_SURE:
        return go("agent_intake", f"Not sure in the IVR ({label}). Listen longer: agent check with the care agent", **done)
    if key in {"AI_VOICE", "AI_ASSISTANT"}:
        why = f"Spoof {p:.0%}: AI voice heard {where}. " + ("Contain it in the IVR" if check["where"] == "ivr"
                                                          else "Contain it during the agent call")
    else:
        why = f"Sure {where} ({label})"
    return go("recommendation", why + " -> Recommendation Agent", **done)


def route(state: ScreenState) -> str:
    return state["next"]


def voiceprint_path(state: ScreenState) -> str | None:
    vp = (state.get("account") or {}).get("voiceprint")
    return str(DATA / vp) if vp else None
