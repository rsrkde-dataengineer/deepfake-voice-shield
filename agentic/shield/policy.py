"""The decision table: one place for every threshold, every next step and where Shield listens. Rules decide; no LLM.

Thresholds come from the calibration in the main project (CLAUDE.md, reports/eval.json):
  * Spectra-AASIST: 0.5 is the model card's threshold (0 of 120 real phone voices reached it in our test set).
    At 0.70 and above we call the voice AI; 0.50-0.70 is "not sure".
  * TitaNet cosine: same speaker >= 0.70 (dev-clean min 0.72 on the phone line); different speaker <= 0.55
    (max 0.51; 0 of 2,280 same-gender impostor pairs reached 0.70).
  * Less than 4 s of speech is less than one Spectra-AASIST window: too little to judge.

Where Shield listens (the three paths):
  A  Voice IVR, the IVR check is sure  -> decided in the IVR. An AI voice is contained there.
  B  Keypad IVR (no voice)             -> the agent check, on the first 15 s with the care agent. An AI voice is
                                          contained there.
  C  Voice IVR, the IVR check not sure -> the agent check too, on everything heard so far (IVR answer + 15 s).
"""
from __future__ import annotations

import os

AI_VOICE_AT = 0.70        # spoof probability at or above this: AI voice, the similarity check is not needed
UNSURE_AT = 0.50          # 0.50-0.70: not sure (the model card threshold is 0.50)
MATCH_AT = 0.70           # voiceprint cosine at or above this: the account holder's voice
NOT_HOLDER_AT = 0.55      # at or below this: someone else's voice
MIN_SPEECH_SECONDS = 4.0  # less speech than this: too little to judge

# Your design skips the similarity check when the voice is clearly AI. Set SHIELD_ALWAYS_SIMILARITY=1 to run it anyway:
# it changes no decision, but "an AI clone OF THIS CUSTOMER" (voiceprint matches) tells the fraud team the customer's
# voice has leaked.
ALWAYS_SIMILARITY = os.getenv("SHIELD_ALWAYS_SIMILARITY", "0").lower() in {"1", "true", "yes"}

AI_DISCLOSURE = ["i am an ai", "i'm an ai", "an ai assistant", "automated assistant", "virtual assistant calling"]

# outcome -> (action, label, next step for the care agent, handoff verified?)
OUTCOMES = {
    "VERIFIED": ("PROCEED", "Verified: the account holder's own voice",
                 "Help the customer. No re-verification needed, also after a transfer.", True),
    "AI_ASSISTANT": ("CONSENT", "Declared AI assistant",
                     "Do not act yet. Send a consent push to the account holder's phone; after approval, help with "
                     "the request. Never treat the assistant as the customer.", False),
    "AI_VOICE": ("ESCALATE", "AI voice: likely a bot or a voice clone",
                 "No credits, discounts, SIM or account changes. Do not hang up: transfer to the fraud desk with "
                 "this card.", False),
    "UNSURE": ("VERIFY", "Not sure: voice may be synthetic",
               "Send a push confirmation to the phone on file before any change, even if the voice sounds right.",
               False),
    "WEAK_MATCH": ("VERIFY", "Weak voiceprint match",
                   "Send a push confirmation to the phone on file (or ask an account-history question) before any "
                   "change.", False),
    "NOT_HOLDER": ("VERIFY", "Human voice, but not the account holder",
                   "Do not discuss account details. Send a push to the account holder's phone; no credits or changes "
                   "unless the owner approves. If the owner says it isn't them, transfer to the fraud desk.", False),
    "NO_VOICEPRINT": ("VERIFY", "No voiceprint on file",
                      "Use normal verification plus a push to the phone on file. Offer voice enrollment (with "
                      "consent).", False),
    "TOO_SHORT": ("VERIFY", "Too little speech to check the voice",
                  "Use normal verification plus a push to the phone on file before any change.", False),
    "CHECKING": ("CHECKING", "Not decided yet: Shield is listening to the first 15 s with you",
                 "Help the caller, but hold any credits or account changes until this card updates (about 15 "
                 "seconds).", False),
    "NOT_SCREENED": ("STANDARD", "Not screened (IVR option not in the pilot)",
                     "Use the normal verification process.", False),
}

# Not sure in the IVR -> listen longer: check again with the agent.
NOT_SURE = {"UNSURE", "WEAK_MATCH", "TOO_SHORT"}

WHERE = {"ivr": "in the IVR", "agent": "with the agent"}
CHECK = {"ivr": "IVR check", "agent": "Agent check"}
PATHS = {
    "A": "Voice IVR: decided in the IVR",
    "B": "Keypad IVR: decided in the first 15 s with the agent",
    "C": "Voice IVR not sure: checked again with the agent",
}
# What the IVR or the contact centre does with the decision, by where it was made.
ROUTES = {
    ("ivr", "ESCALATE"): "Contained in the IVR: no self-service, the IVR routes the call to the fraud desk with this "
                         "card. Never hung up.",
    ("ivr", "CONSENT"): "The IVR sends the consent push to the account holder, then routes the call to a care agent.",
    ("ivr", "PROCEED"): "The IVR routes the call to a care agent with the trust token.",
    ("ivr", "VERIFY"): "The IVR routes the call to a care agent with this card.",
    ("agent", "ESCALATE"): "Contained during the agent call: the card turns red and the agent transfers the call to the "
                           "fraud desk. Never hung up.",
    ("agent", "CONSENT"): "The care agent waits for the owner's consent before acting.",
    ("agent", "PROCEED"): "The care agent's card turns green: no re-verification, also after a transfer.",
    ("agent", "VERIFY"): "The care agent's card shows the next step.",
    ("agent", "CHECKING"): "The call is with a care agent; Shield listens to the first 15 s of the caller's speech.",
}


def disclosed_ai(transcript: str) -> bool:
    text = transcript.lower()
    return any(p in text for p in AI_DISCLOSURE)


def needs_similarity(spoof: float) -> bool:
    """The orchestrator's routing rule after the Synthetic Voice Agent."""
    return ALWAYS_SIMILARITY or spoof < AI_VOICE_AT


def classify(spoof: float | None, similarity: float | None, transcript: str = "", seconds: float | None = None) -> str:
    """The outcome of one voice check. similarity None means: not run (AI voice) or no voiceprint on file."""
    if seconds is not None and seconds < MIN_SPEECH_SECONDS:
        return "TOO_SHORT"
    if spoof >= AI_VOICE_AT:
        return "AI_ASSISTANT" if disclosed_ai(transcript) else "AI_VOICE"
    if spoof >= UNSURE_AT:
        return "UNSURE"
    if similarity is None:
        return "NO_VOICEPRINT"
    if similarity >= MATCH_AT:
        return "VERIFIED"
    return "WEAK_MATCH" if similarity > NOT_HOLDER_AT else "NOT_HOLDER"


def path_of(checks: list[dict]) -> str | None:
    """A, B or C from the checks that ran (see the module docstring)."""
    if not checks:
        return None
    if checks[0]["where"] == "agent":
        return "B"
    return "C" if len(checks) > 1 else "A"


def decide(spoof: float | None, similarity: float | None, transcript: str = "", screened: bool = True,
           seconds: float | None = None, key: str | None = None) -> dict:
    """The outcome for one voice sample (or a given outcome key, e.g. CHECKING)."""
    if key is None:
        too_short = seconds is not None and seconds < MIN_SPEECH_SECONDS
        no_check = not screened or (spoof is None and not too_short)
        key = "NOT_SCREENED" if no_check else classify(spoof, similarity, transcript, seconds)
    action, label, next_step, verified = OUTCOMES[key]
    return {"outcome": key, "action": action, "label": label, "next_step": next_step, "verified": verified,
            "evidence": evidence(spoof, similarity, key, seconds)}


def evidence(spoof: float | None, similarity: float | None, key: str, seconds: float | None = None) -> list[str]:
    lines = []
    if key == "TOO_SHORT":
        lines.append(f"Too little speech to judge ({seconds:.0f} s; Shield needs at least {MIN_SPEECH_SECONDS:.0f} s)")
    if spoof is not None:
        verdict = "AI voice" if spoof >= AI_VOICE_AT else "not sure" if spoof >= UNSURE_AT else "human voice"
        lines.append(f"Synthetic Voice Agent (Spectra-AASIST): spoof probability {spoof:.0%} -> {verdict}")
    if similarity is not None:
        verdict = ("matches the account holder" if similarity >= MATCH_AT else
                   "weak match" if similarity > NOT_HOLDER_AT else "not the account holder's voice")
        lines.append(f"Similarity Agent (NVIDIA TitaNet): voiceprint score {similarity:.2f} -> {verdict}")
        if spoof is not None and spoof >= AI_VOICE_AT and similarity >= MATCH_AT:
            lines.append("The AI voice matches the account holder's voiceprint: a targeted clone of this customer")
    elif key in {"AI_VOICE", "AI_ASSISTANT"}:
        lines.append("Similarity Agent skipped: the voice is clearly AI, so the voiceprint can't change the decision")
    return lines
