"""Live Demo replay for every voice: Shield's models on the audio heard so far, every 2 seconds, and the words as spoken.

For each voice in the voice library (Voice samples 3), on exactly the audio the Live Demo plays (the recording, first
45 s at most; Pooja's Game clip, because the rest of her recording is her voiceprint):
  - Spectra-AASIST (Shield today), Spectra-AASIST + AASIST3 (in testing) and, where a voiceprint is on file, NVIDIA
    TitaNet, each on everything heard so far through the simulated 8 kHz G.711 phone line, at 4, 6, 8 ... seconds and
    at the end; with the phase-1 decision (agentic/shield/policy.py) at each step.
  - NVIDIA Parakeet (parakeet-tdt-0.6b-v2) transcribes the clean audio, with a time for every word.
The page plays these back in step with the audio: a replay of the models' real outputs, like the use-case calls.

    cd <repo> && PYTORCH_ENABLE_MPS_FALLBACK=1 .venv-ml/bin/python svp/voice_timeline.py [--fresh]
Writes <OWN>/voice_timeline.json and <site>/lv_*.m4a. A re-run only does the voices that are new.
"""
import importlib.util
import json
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
import soundfile as sf

sys.path.insert(0, str(Path(__file__).resolve().parent))
import voice_library as VL  # noqa: E402
from vshield.audio import SR, resample, telephone  # noqa: E402

OUT = VL.OWN / "voice_timeline.json"
STEP, FIRST, CAP = 2.0, 4.0, 45.0          # a step every 2 s from 4 s (one detector window); at most 45 s per voice
PB_SR = 24_000                             # playback sample rate

spec = importlib.util.spec_from_file_location("shield_policy", VL.REPO / "agentic" / "shield" / "policy.py")
policy = importlib.util.module_from_spec(spec)
spec.loader.exec_module(policy)


def level(y: np.ndarray, sr: int, db: float = -20.0) -> np.ndarray:
    """Same loudness for every voice, for playback only (nothing trimmed, so the timing stays the scored audio's)."""
    f = int(0.02 * sr)
    n = len(y) // f
    rms = np.sqrt((y[: n * f].reshape(n, f) ** 2).mean(axis=1) + 1e-12)
    active = rms[rms > rms.max() * 0.05]
    y = y * 10 ** ((db - 20 * np.log10(np.sqrt((active ** 2).mean()))) / 20)
    return (y / max(1.0, np.abs(y).max() / 0.95)).astype(np.float32)


def audio_for(c: dict) -> tuple[np.ndarray, np.ndarray, float]:
    """(16 kHz audio that is scored, 24 kHz audio that is played, full length of the recording in seconds)."""
    y, sr = VL.load16(c["path"])
    full = len(y) / sr
    if c["holder"] == "pooja":                                        # her Game clip: the rest is her voiceprint
        y24 = VL.cut(VL.tidy(resample(y, sr, PB_SR), PB_SR), PB_SR)
        return resample(y24, PB_SR, SR).astype(np.float32), y24, full
    y = y[: int(CAP * sr)]
    return resample(y, sr, SR).astype(np.float32), level(resample(y, sr, PB_SR), PB_SR), full


def steps(phone: np.ndarray, enrolled) -> list[dict]:
    dur = len(phone) / SR
    times = list(np.arange(FIRST, dur + 1e-6, STEP))
    if not times or dur - times[-1] > 0.3:
        times.append(dur)
    out = []
    for t in times:
        s = VL.score(phone[: int(t * SR)], enrolled)
        sim = s.get("sim")
        d = policy.decide(s["today_p"], sim, seconds=float(t))
        out.append({"t": round(float(t), 2), "p": s["today_p"], "ens": s["max_spoof"], "ensAI": s["ens_min"] < VL.ENS_AT,
                    "sim": sim, "action": d["action"], "outcome": d["outcome"], "label": d["label"]})
    return out


def transcribe(model, wav: Path) -> tuple[list, list]:
    hyp = model.transcribe([str(wav)], timestamps=True, verbose=False)[0]
    ts = getattr(hyp, "timestamp", None) or {}
    words = [[w["word"], round(w["start"], 2), round(w["end"], 2)] for w in ts.get("word", [])]
    segs = [[s["segment"], round(s["start"], 2), round(s["end"], 2)] for s in ts.get("segment", [])]
    return words, segs


def main() -> None:
    t0 = time.time()
    fresh = "--fresh" in sys.argv
    done = {} if fresh or not OUT.exists() else json.loads(OUT.read_text())
    print("Loading Spectra-AASIST, Spectra-AASIST3, TitaNet and Parakeet ...", flush=True)
    VL.models()
    enrol = VL.enrolments()
    import nemo.collections.asr as nemo_asr
    asr = nemo_asr.models.ASRModel.from_pretrained("nvidia/parakeet-tdt-0.6b-v2").eval()
    VL.WORK.mkdir(parents=True, exist_ok=True)
    for c in VL.manifest():
        cid = c["id"] or VL.clip_name(c["path"])
        if cid in done:
            continue
        a16, y24, full = audio_for(c)
        holder = c["holder"] if c["holder"] in enrol else None
        tl = steps(telephone(a16).astype(np.float32), enrol[holder] if holder else None)
        wav16, wav24 = VL.WORK / f"lv_{cid}_16k.wav", VL.WORK / f"lv_{cid}.wav"
        sf.write(wav16, a16, SR)
        sf.write(wav24, y24, PB_SR)
        m4a = VL.SITE / f"lv_{cid}.m4a"
        subprocess.run(["afconvert", "-f", "m4af", "-d", "aac", "-b", "64000", str(wav24), str(m4a)], check=True)
        words, segs = transcribe(asr, wav16)
        done[cid] = {"audio": m4a.name, "seconds": round(len(a16) / SR, 2), "full": round(full, 1),
                     "cut": full > len(a16) / SR + 0.5, "voiceprint": bool(holder), "steps": tl, "words": words,
                     "segments": segs}
        OUT.write_text(json.dumps(done))
        last = tl[-1]
        print(f"{time.time() - t0:6.0f}s {cid:34s} {len(a16) / SR:5.1f}s {len(tl):2d} steps  today {last['p']:5.0%}  "
              f"{last['action']:8s} words {len(words):3d}  '{' '.join(w[0] for w in words[:7])}'", flush=True)
    print(f"voice_timeline.json: {len(done)} voices ({time.time() - t0:.0f} s)")


if __name__ == "__main__":
    main()
