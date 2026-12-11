"""The two ML agents. Each wraps one model, applies its calibrated threshold and explains its result in plain English.
They run on the check in progress: the IVR answer (the IVR check) or everything heard with the agent (the agent check).

Synthetic Voice Agent: Spectra-AASIST (spoof probability). Similarity Agent: NVIDIA TitaNet-Large (cosine similarity
to the enrolled voiceprint). The AASIST3 ensemble runs in shadow only until the Tech Coach approves it (DESIGN.md).
"""
from __future__ import annotations

from vshield.detectors import MODEL_NAMES

from .. import models
from ..policy import AI_VOICE_AT, CHECK, MATCH_AT, NOT_HOLDER_AT, UNSURE_AT
from ..state import ScreenState
from .orchestrator import step, voiceprint_path


def synthetic_agent(state: ScreenState) -> dict:
    check = state["check"]
    p = (models.live_spoof(check["paths"], check["heard"]) if state["ivr"]["live"]
         else models.stored_scores(state["call_id"], check["heard"])["spoof_probability"])
    verdict = "AI voice" if p >= AI_VOICE_AT else "not sure" if p >= UNSURE_AT else "human voice"
    kind = "alert" if p >= UNSURE_AT else "ok"
    return {"synthetic": {"spoof_probability": p, "verdict": verdict, "model": MODEL_NAMES["synthetic_voice"]},
            "trace": [step("Synthetic Voice Agent", f"{CHECK[check['where']]} ({check['seconds']:.0f} s): "
                                                    f"Spectra-AASIST spoof probability {p:.0%}: {verdict}", kind)]}


def similarity_agent(state: ScreenState) -> dict:
    check, vp = state["check"], voiceprint_path(state)
    if not vp:
        return {"similarity": {"voice_similarity": None, "verdict": "no voiceprint on file"},
                "trace": [step("Similarity Agent", "No voiceprint on file for this account", "alert")]}
    s = (models.live_similarity(check["paths"], vp, check["heard"]) if state["ivr"]["live"]
         else models.stored_scores(state["call_id"], check["heard"])["voice_similarity"])
    verdict = ("matches the account holder" if s >= MATCH_AT else "weak match" if s > NOT_HOLDER_AT
               else "not the account holder's voice")
    return {"similarity": {"voice_similarity": s, "verdict": verdict, "model": MODEL_NAMES["voiceprint"]},
            "trace": [step("Similarity Agent", f"{CHECK[check['where']]} ({check['seconds']:.0f} s): "
                                               f"TitaNet voiceprint score {s:.2f}: {verdict}",
                           "ok" if s >= MATCH_AT else "alert")]}
