"""Score the IVR voice sample of every demo call with the real models and store the result (run in ../.venv-ml).

    ../.venv-ml/bin/python scripts/score_ivr_samples.py

The IVR sample is the first 15 s of the caller's speech (or all of it, if the caller says less). Spectra-AASIST gives
the spoof probability, NVIDIA TitaNet the cosine similarity to the account's enrolled voiceprint. Both are stored so
the agents run on any laptop without torch. The live path (shield.models) runs the same two functions.
"""
from __future__ import annotations

import json
import sys
import time
from datetime import date
from pathlib import Path

AGENTIC = Path(__file__).resolve().parents[1]
REPO = AGENTIC.parent
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(AGENTIC))

from vshield import detectors  # noqa: E402
from vshield.audio import SR, load_wav  # noqa: E402
from vshield.session import DATA, list_calls, load_accounts  # noqa: E402

from shield.ivr import SAMPLE_SECONDS, sample_transcript  # noqa: E402

OUT = AGENTIC / "data" / "ivr_samples.json"


def main() -> None:
    accounts = load_accounts()
    detectors.load()
    out = {"sample_seconds": SAMPLE_SECONDS, "models": detectors.MODEL_NAMES, "date": date.today().isoformat(),
           "calls": {}}
    for cid in list_calls():
        call = json.loads((DATA / "calls" / f"{cid}.json").read_text())
        audio, _ = load_wav(str(DATA / call["audio"]["caller"]))
        y = audio[: int(SAMPLE_SECONDS * SR)]
        enrolled, _ = load_wav(str(DATA / accounts[call["account_id"]]["voiceprint"]))
        t0 = time.time()
        p, s = detectors.synthetic_probability(y), detectors.voice_similarity(y, enrolled)
        out["calls"][cid] = {"seconds": round(len(y) / SR, 1), "spoof_probability": round(p, 4),
                             "voice_similarity": round(s, 4), "transcript": sample_transcript(call)}
        print(f"  {cid:20s} {len(y) / SR:5.1f}s  spoof {p:.2f}  voiceprint {s:.2f}  ({time.time() - t0:.1f}s)")
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(json.dumps(out, indent=2) + "\n")
    print("wrote", OUT.relative_to(REPO))


if __name__ == "__main__":
    main()
