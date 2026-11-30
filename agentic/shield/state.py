"""The shared state that flows through the graph (one IVR screening)."""
from __future__ import annotations

import operator
from typing import Annotated, TypedDict


class ScreenState(TypedDict, total=False):
    # input: a demo call to replay, or a live request from the IVR
    call_id: str | None
    request: dict | None            # live: {account_id, option, audio_path, transcript?, ani?}
    # set by the IVR intake
    ivr: dict                       # option, option_name, screened, sample_seconds, transcript, ani, account_id, live
    account: dict
    # set by the agents
    synthetic: dict                 # {spoof_probability, verdict, model}
    similarity: dict                # {voice_similarity, verdict, model} or {skipped / no_voiceprint}
    next: str                       # the orchestrator's routing decision
    decision: dict                  # policy.decide() output
    recommendation: dict            # {story, story_source, card, trust_token}
    trace: Annotated[list, operator.add]   # one line per step, for the terminal, UI and LangSmith
