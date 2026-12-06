"""The shared state that flows through the graph (one screened call: the IVR check and/or the agent check)."""
from __future__ import annotations

import operator
from typing import Annotated, TypedDict


class ScreenState(TypedDict, total=False):
    # input: a demo call to replay, or a live request from the IVR / contact centre
    call_id: str | None
    request: dict | None            # live: {account_id, option, ivr_type, audio_path?, agent_audio_path?, ...}
    ivr_type: str                   # demo: "voice" or "keypad"
    ivr_seconds: float              # demo: how long the caller speaks in a voice IVR (15 full answer, 3 short)
    upto: str                       # "call" (both checks) or "ivr" (stop after the IVR: POST /ivr/screen)
    # set by the intakes
    ivr: dict                       # option, option_name, screened, ivr_type, transcript, ani, account_id, live
    account: dict
    check: dict | None              # the check in progress: where (ivr / agent), seconds, heard, transcript, paths
    # set by the agents
    synthetic: dict | None          # {spoof_probability, verdict, model} for the check in progress
    similarity: dict | None         # {voice_similarity, verdict, model} or {no voiceprint}
    checks: Annotated[list, operator.add]   # finished checks: where, seconds, spoof, similarity, outcome
    next: str                       # the orchestrator's routing decision
    decision: dict                  # policy.decide() output + where, path, route
    recommendation: dict            # {story, story_source, card, trust_token}
    trace: Annotated[list, operator.add]   # one line per step, for the terminal, UI and LangSmith
