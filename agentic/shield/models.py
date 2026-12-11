"""Where the two model scores come from: stored (default, no torch needed) or live (the real models on WAV files).

Stored scores were produced by scripts/score_ivr_samples.py with the same two functions the live path calls, on the
first 15 s of each demo call's caller audio and, for the agent check, on the first 18 s and 30 s (everything heard so far).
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


def stored_scores(call_id: str, heard: float = SAMPLE_SECONDS) -> dict:
    """Scores on the first `heard` seconds of the caller's speech (the longest stored window that fits)."""
    c = stored()["calls"][call_id]
    windows = {SAMPLE_SECONDS: c, **{float(k): v for k, v in c.get("longer", {}).items()}}
    return windows[max([w for w in windows if w <= heard] or [SAMPLE_SECONDS])]


def total_seconds(call_id: str) -> float:
    return stored()["calls"][call_id]["total_seconds"]


def live_available() -> bool:
    try:
        from vshield import detectors
        return detectors.available()
    except Exception:
        return False


def _sample(paths: list[str], seconds: float):
    """The WAV files back to back (IVR answer, then the agent call), cut to the first `seconds`."""
    import numpy as np
    from vshield.audio import SR, load_wav, resample
    parts = []
    for path in paths:
        y, sr = load_wav(path)
        parts.append(resample(y, sr, SR) if sr != SR else y)
    return np.concatenate(parts)[: int(seconds * SR)], SR


def duration(path: str) -> float:
    from vshield.audio import load_wav
    y, sr = load_wav(path)
    return round(len(y) / sr, 1)


def live_spoof(paths: list[str], seconds: float = SAMPLE_SECONDS) -> float:
    from vshield import detectors
    y, _ = _sample(paths, seconds)
    return round(detectors.synthetic_probability(y), 4)


def live_similarity(paths: list[str], voiceprint_path: str, seconds: float = SAMPLE_SECONDS) -> float:
    from vshield import detectors
    y, _ = _sample(paths, seconds)
    enrolled, _ = _sample([voiceprint_path], SAMPLE_SECONDS)
    return round(detectors.voice_similarity(y, enrolled), 4)
