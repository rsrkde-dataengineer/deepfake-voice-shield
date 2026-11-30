"""The decision table: one place for every threshold and every next step. Rules decide; no LLM touches this.

Thresholds come from the calibration in the main project (CLAUDE.md, reports/eval.json):
  * Spectra-AASIST: 0.5 is the model card's threshold (0 of 120 real phone voices reached it in our test set).
    At 0.70 and above we call the voice AI; 0.50-0.70 is "not sure".
  * TitaNet cosine: same speaker >= 0.70 (dev-clean min 0.72 on the phone line); different speaker <= 0.55
    (max 0.51; 0 of 2,280 same-gender impostor pairs reached 0.70).
"""
from __future__ import annotations

import os

AI_VOICE_AT = 0.70        # spoof probability at or above this: AI voice, the similarity check is not needed
UNSURE_AT = 0.50          # 0.50-0.70: not sure (the model card threshold is 0.50)
MATCH_AT = 0.70           # voiceprint cosine at or above this: the account holder's voice
NOT_HOLDER_AT = 0.55      # at or below this: someone else's voice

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
    "NOT_SCREENED": ("STANDARD", "Not screened (IVR option not in the pilot)",
                     "Use the normal verification process.", False),
}


def disclosed_ai(transcript: str) -> bool:
    text = transcript.lower()
    return any(p in text for p in AI_DISCLOSURE)


def needs_similarity(spoof: float) -> bool:
    """The orchestrator's routing rule after the Synthetic Voice Agent."""
    return ALWAYS_SIMILARITY or spoof < AI_VOICE_AT


def decide(spoof: float | None, similarity: float | None, transcript: str = "", screened: bool = True) -> dict:
    """The outcome for one IVR sample. similarity None means: not run (AI voice) or no voiceprint on file."""
    if not screened or spoof is None:
        key = "NOT_SCREENED"
    elif spoof >= AI_VOICE_AT:
        key = "AI_ASSISTANT" if disclosed_ai(transcript) else "AI_VOICE"
    elif spoof >= UNSURE_AT:
        key = "UNSURE"
    elif similarity is None:
        key = "NO_VOICEPRINT"
    elif similarity >= MATCH_AT:
        key = "VERIFIED"
    elif similarity > NOT_HOLDER_AT:
        key = "WEAK_MATCH"
    else:
        key = "NOT_HOLDER"
    action, label, next_step, verified = OUTCOMES[key]
    return {"outcome": key, "action": action, "label": label, "next_step": next_step, "verified": verified,
            "evidence": evidence(spoof, similarity, key)}


def evidence(spoof: float | None, similarity: float | None, key: str) -> list[str]:
    lines = []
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
