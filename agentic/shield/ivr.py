"""The IVR integration layer: the menu, which options are screened, the IVR type and the voice samples.

Shield listens wherever it can hear the caller:
  * Voice IVR (the caller speaks to the IVR): the IVR check runs on the caller's answer (~15 s).
  * Keypad IVR (touch-tone only, no voice): the agent check runs on the first 15 s of the caller's speech with the
    care agent.
  * Voice IVR, but the IVR check is not sure: the agent check runs too, on everything heard so far.

In production the IVR platform calls POST /ivr/screen and the contact-centre platform POST /call/screen (shield/api.py).
Here the seven demo calls are replayed: the samples are cut from each call's real caller audio.
"""
from __future__ import annotations

import os

SAMPLE_SECONDS = 15.0     # a full voice-IVR answer: phrase repeat + reason for calling
SHORT_ANSWER_SECONDS = 3.0  # demo: a caller who only says a few words ("SIM change") in the voice IVR
AGENT_SECONDS = 15.0      # the agent check: the first 15 s of the caller's speech with the care agent

IVR_TYPES = {"voice": "Voice IVR (the caller speaks)", "keypad": "Keypad IVR (touch-tone only)"}

MENU = {                  # option -> (name, the IVR intents it covers)
    1: ("Billing question", {"billing_question"}),
    2: ("Device or SIM change", {"sim_change"}),
    3: ("Move my number to another carrier", {"port_out"}),
    7: ("Save desk: cancel service or retention offers", {"retention", "cancel_service"}),
}

# Which options Shield screens. Pilot = "7" (save desk). The demo screens every option so all seven calls show.
_screen = os.getenv("SHIELD_SCREEN_OPTIONS", "all").strip().lower()
SCREENED = set(MENU) if _screen in {"", "all"} else {int(x) for x in _screen.split(",") if x.strip()}


def option_for(intent: str) -> int:
    return next((o for o, (_, intents) in MENU.items() if intent in intents), 1)


def is_screened(option: int) -> bool:
    return option in SCREENED


def transcript_upto(call: dict, seconds: float) -> str:
    """What the caller said in the first `seconds` of their speech (the caller audio is their turns back to back)."""
    said = [t["text"] for t in call["turns"] if t["speaker"] == "caller" and t["audio_span"][0] < seconds]
    return " ".join(said)


def sample_transcript(call: dict) -> str:
    return transcript_upto(call, SAMPLE_SECONDS)
