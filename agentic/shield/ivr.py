"""The IVR integration layer: the menu, which options are screened, and the 15-second voice sample.

In production the IVR platform calls POST /ivr/screen (shield/api.py) after the caller picks an option and repeats a
phrase. Here the seven demo calls are replayed: the sample is cut from each call's real caller audio.
"""
from __future__ import annotations

import os

SAMPLE_SECONDS = 15.0     # what the IVR collects: phrase repeat + reason for calling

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


def sample_transcript(call: dict) -> str:
    """What the caller said inside the sample window (the caller audio is the caller's turns back to back)."""
    said = [t["text"] for t in call["turns"] if t["speaker"] == "caller" and t["audio_span"][0] < SAMPLE_SECONDS]
    return " ".join(said)
