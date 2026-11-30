"""Where the two model scores come from: stored (default, no torch needed) or live (the real models on a WAV file).

Stored scores were produced by scripts/score_ivr_samples.py with the same two functions the live path calls.
Live needs the ML packages (torch, NeMo): run from ../.venv-ml with this folder's requirements added (RUNBOOK.md).
"""
from __future__ import annotations

import json
from functools import lru_cache

from . import AGENTIC
from .ivr import SAMPLE_SECONDS

STORED = AGENTIC / "data" / "ivr_samples.json"


@lru_cache(maxsize=1)
def stored() -> dict:
    return json.loads(STORED.read_text())


def stored_scores(call_id: str) -> dict:
    return stored()["calls"][call_id]


def live_available() -> bool:
    try:
        from vshield import detectors
        return detectors.available()
    except Exception:
        return False


def _sample(path: str):
    from vshield.audio import SR, load_wav, resample
    y, sr = load_wav(path)
    if sr != SR:
        y = resample(y, sr, SR)
    return y[: int(SAMPLE_SECONDS * SR)], SR


def live_spoof(audio_path: str) -> float:
    from vshield import detectors
    y, _ = _sample(audio_path)
    return round(detectors.synthetic_probability(y), 4)


def live_similarity(audio_path: str, voiceprint_path: str) -> float:
    from vshield import detectors
    y, _ = _sample(audio_path)
    enrolled, _ = _sample(voiceprint_path)
    return round(detectors.voice_similarity(y, enrolled), 4)
