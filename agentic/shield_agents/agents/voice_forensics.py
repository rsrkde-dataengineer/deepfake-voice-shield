"""Voice Forensics: is the voice synthetic, and is it the account holder? Two measured models, no LLM."""
from __future__ import annotations

from ..state import CallState
from ..tools import score_voice
from .common import first_turn, is_off, newest, note

NAME = "Voice Forensics"


def voice_forensics(state: CallState) -> dict:
    if is_off(state, "voice_forensics"):
        return {"trace": [note(state, NAME, "Switched off: no deepfake detector, no voiceprint", "off")]} \
            if first_turn(state) else {}
    turn = newest(state)
    if not turn or turn["speaker"] != "caller" or not turn.get("audio_span"):
        return {}                                   # only new caller audio changes the voice evidence
    r = score_voice.invoke({"caller_turn": turn, "account": state["account"]})
    sv, vp = r["synthetic_voice"], r["voiceprint"]
    out = {"signals": {"synthetic_voice": sv, "voiceprint": vp}}
    if not sv["available"]:
        out["trace"] = [note(state, NAME, f"Listening: {r['seconds']:.1f} s of caller speech so far")]
        return out
    match = vp.get("details", {}).get("matched")
    text = f"Deepfake detector {r['p_synthetic']:.0%} synthetic · voiceprint {r['similarity']:.2f} " \
           f"({'matches' if match else 'does not match'} the account holder)"
    alert = r["p_synthetic"] > 0.5 or not match
    out["trace"] = [note(state, NAME, text, "alert" if alert else "info",
                         p_synthetic=r["p_synthetic"], similarity=r["similarity"])]
    return out
