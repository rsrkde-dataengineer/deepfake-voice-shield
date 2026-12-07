"""Voice library for the SVP site's Game tab: every clip in "Voice samples 3", scored by Shield's models.

For every clip, clean and through the simulated 8 kHz G.711 phone line:
  - Shield today: Spectra-AASIST, mean bona fide logit, model-card threshold (vshield.detectors) -> p(synthetic)
  - Jegan's ensemble (in testing): Spectra-AASIST + Spectra-AASIST3, worst 4.04 s window, AI if either model's worst
    bona fide logit is below 0 (Voice samples 2/spectra-aasist.ipynb, ported in jegan_ensemble_check.py). Also reported
    at the calibrated threshold -3.54, which flags none of the 240 dev-clean real clips (jegan_review.md).
  - NVIDIA TitaNet voiceprint vs the person the clip claims to be, when we have another recording of them.

Game clips (about 10 s, loudness-matched, .m4a) are cut, written into the site folder and scored on exactly the audio
that is played. The four original Game callers (from the demo calls) get the ensemble score of their quiz clip too.

Every clip also gets a playable excerpt for the site's Evidence page (the latest test run, all voices): the Game clips
reuse their lib_*.m4a, the others are written as v2_*.m4a. The table scores are on the whole recording.

Writes <OWN>/library.json (read by site_build/export.py), <OWN>/voice_library_results.csv and .md (the full table) and
caches scores in <OWN>/voice_library_scores.json (re-runs only score what is new; --fresh re-scores everything and
cross-checks "Shield today" against the product's own detector, vshield.detectors.synthetic_probability).

    cd <repo> && PYTORCH_ENABLE_MPS_FALLBACK=1 .venv-ml/bin/python svp/voice_library.py [--fresh]
"""
import re
import csv
import json
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

import numpy as np
import soundfile as sf

REPO = Path(__file__).resolve().parents[1]
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(HERE))
from vshield import detectors  # noqa: E402
from vshield.audio import SR, load_wav, resample, telephone  # noqa: E402
from vshield.session import DATA, load_call  # noqa: E402

from jegan_ensemble_check import jegan_windows, load_v3, preemph, shield_today  # noqa: E402
from own_calls import read_any, tidy  # noqa: E402

SAMPLES = Path("/Users/shivashankar/Downloads/Voice samples 3")      # Voice samples 2 + 29 voices from Grok's gallery
OWN = Path("/Users/shivashankar/Downloads/Shield own voices")
SITE, WORK = OWN / "site" / "Deepfake Voice Shield SVP", OWN / "work"
CACHE, LIBRARY = OWN / "voice_library_scores.json", OWN / "library.json"
ENS_AT, ENS_SAFE_AT, TODAY_AT, MATCH_AT, NOT_HOLDER_AT = 0.0, -3.54, 0.5, 0.70, 0.55

# Who made each voice. "kind": clone = copies a real person's voice; tts = a stock or designed AI voice; human = real.
QWEN = ("Qwen3-TTS", "Alibaba's open-source text-to-speech (voice design and zero-shot voice cloning)")
MAKERS = {
    "elevenlabs": ("ElevenLabs", "a commercial AI voice service"),
    "elevenlabs_clone": ("ElevenLabs voice clone", "ElevenLabs' instant voice cloning"),
    "gpt": ("ChatGPT voice", "OpenAI's voice mode"),
    "gemini": ("Gemini", "Google's Gemini app voice"),
    "aistudio": ("Gemini TTS", "Google AI Studio text-to-speech"),
    "grok": ("Grok voice", "xAI's Grok voices"),
    "qwen": QWEN,
    "app_clone": ("Voice-cloning app", "a consumer voice-cloning app (name not recorded)"),
    "notebooklm": ("Unconfirmed", "looks like a NotebookLM Audio Overview; source not recorded"),
    "kokoro": ("Kokoro", "open-source text-to-speech (Kokoro-82M)"),
    "chatterbox": ("Chatterbox", "Resemble AI's open-source voice cloning"),
    "human": ("Real human", ""),
}


GROK_GALLERY = ["altair", "ara", "atlas", "aurora", "carina", "castor", "celeste", "cosmo", "eve", "helios", "helix",
                "iris", "kepler", "leo", "liora", "lumen", "luna", "lux", "naksh", "orion", "perseus", "rex", "rigel",
                "sal", "sirius", "ursa", "zagan", "zenith"]


def entry(path, maker, truth, who="", holder=None, clip_id=None):
    return {"path": path, "maker": maker, "truth": truth, "who": who, "holder": holder, "id": clip_id}


def manifest() -> list[dict]:
    """Every clip in Voice samples 3 (= Voice samples 2 + the Grok gallery). truth: real | ai | unknown. id: Game clips."""
    m = [
        entry("genuine voice - pavi.mp3", "human", "real", "Pavithra (teammate), 31 s recording: her voiceprint on file"),
        entry("Original voice - pavi.ogg", "human", "real", "Pavithra (teammate), a voice note", "pavithra", "lib_pavithra"),
        entry("genuine voice - pooja.ogg", "human", "real", "Pooja (teammate)", "pooja", "lib_pooja"),
        entry("human rep vs human customer Convo_.ogg", "human", "real", "Two real people: a rep and a customer", None,
              "lib_human_convo"),
        entry("pavis voice clone - more accurate.mp3", "app_clone", "ai", "AI clone of Pavithra", "pavithra",
              "lib_pavithra_clone_app"),
        entry("pavi_s voice clone.ogg", "app_clone", "ai", "AI clone of Pavithra", "pavithra", "lib_pavithra_clone_2"),
        entry("elevenlabs_clone_jegan.mp3", "elevenlabs_clone", "ai", "AI clone of Jegan (teammate)", None,
              "lib_elevenlabs_clone"),
        entry("Building_a_Perfect_AI_Voice_Detector.m4a", "notebooklm", "unknown", "Two-host audio discussion, 6 min"),
    ]
    for i in (1, 2, 3):
        m.append(entry(f"elevenlab_{i}.mp3", "elevenlabs", "ai", "Stock AI voice", None,
                       f"lib_elevenlabs_{i}" if i in (2, 3) else None))
    gpt = {"gpt voice 1.mp3": "lib_gpt_1", "gpt 2.mp3": None, "gpt 3.mp3": None, "gpt 4 like human.mp3": "lib_gpt_4",
           "gpt 5 .mp3": None, "gpt 6_.ogg": None}
    for f, cid in gpt.items():
        m.append(entry(f, "gpt", "ai", "AI voice" + (", asked to sound human" if "like human" in f else ""), None, cid))
    gem = {"Gemini 1 like human_.mp3": "lib_gemini_1", "Gemini 2.mp3": None, "gemini 3 like human_.mp3": None,
           "gemini 4.mp3": "lib_gemini_4", "gemini 5 like human.mp3": None, "gemini 6 like human.mp3": None}
    for f, cid in gem.items():
        m.append(entry(f, "gemini", "ai", "AI voice" + (", asked to sound human" if "like human" in f else ""), None, cid))
    for i, f in enumerate(sorted((SAMPLES / "aistudio").glob("*.wav"))):
        m.append(entry(f"aistudio/{f.name}", "aistudio", "ai", "AI voice", None, "lib_aistudio_1" if i == 0 else None))
    m.append(entry("grok 1 like human.mp3", "grok", "ai", "AI voice, asked to sound human", None, "lib_grok_1"))
    m.append(entry("grok 2 like human.mp3", "grok", "ai", "AI voice, asked to sound human", None, "lib_grok_2"))
    for name in GROK_GALLERY:                      # Voice samples 3: one short clip per Grok voice, named after it
        m.append(entry(f"{name}.mp3" if name != "zenith" else "grok/zenith.mp3", "grok", "ai",
                       f"Grok voice '{name.capitalize()}'"))
    m.append(entry("f3a2142c-fea7-47c7-9fdb-937a0c9e2767.mp3", "grok", "ai", "AI voice"))
    qwen_game = {"qwen2/turn_02_customer (1).wav": "lib_qwen_customer", "qwen/turn_13_agent_sarah.wav": "lib_qwen_sarah",
                 "test_voice_new/qwen_1.wav": "lib_qwen_1"}
    for folder in ("qwen", "qwen2", "test_voice_new"):
        for f in sorted((SAMPLES / folder).glob("*.wav")):
            rel = f"{folder}/{f.name}"
            who = ("AI customer 'Alex' negotiating a bill" if "customer" in f.name else
                   "AI care agent 'Marcus'" if "marcus" in f.name else "AI care agent 'Sarah'" if "sarah" in f.name else
                   "Whole AI-generated negotiation call" if "full_" in f.name else "AI voice")
            m.append(entry(rel, "qwen", "ai", who, None, qwen_game.get(rel)))
    return m


# The Game: round 1 opens with the two AI voices hardest to pick by ear (ElevenLabs clone, ChatGPT asked to sound
# human; Shield today catches both) next to the two human callers the director asked for (Test your ears E and F).
# Then each round mixes a real voice with AI voices from different makers. Quiz ids are the demo calls; lib_* are clips
# from Voice samples 2.
ROUNDS = [
    ["lib_elevenlabs_clone", "genuine_new_number", "lib_gpt_4", "human_negotiator"],
    ["ai_negotiator", "lib_pooja", "voice_clone", "lib_gemini_1"],
    ["lib_qwen_customer", "lib_pavithra", "lib_grok_2", "lib_pavithra_clone_app"],
    ["lib_elevenlabs_2", "lib_aistudio_1", "lib_human_convo", "lib_qwen_sarah"],
    ["lib_gpt_1", "lib_pavithra_clone_2", "genuine_customer", "lib_grok_1"],
    ["lib_qwen_1", "human_impersonator", "lib_gemini_4", "lib_elevenlabs_3"],
]
QUIZ_MAKER = {"ai_negotiator": "kokoro", "voice_clone": "chatterbox", "genuine_customer": "human",
              "genuine_new_number": "human", "human_impersonator": "human", "human_negotiator": "human"}

# ---------------------------------------------------------------------------------------------------------------------
_V1 = _V3 = _TORCH = None


def models():
    global _V1, _V3, _TORCH
    if _V1 is None:
        _V1, _TORCH = detectors._spectra()
        _V3, _ = load_v3()
    return _V1, _V3, _TORCH


def logits(model, wins: list[np.ndarray], batch: int = 4) -> np.ndarray:
    """(windows, 2) raw logits [spoof, bona fide] on pre-emphasised windows, a few at a time."""
    torch = models()[2]
    out = []
    with torch.inference_mode():
        for i in range(0, len(wins), batch):
            x = torch.from_numpy(np.stack([preemph(w) for w in wins[i:i + batch]]).astype(np.float32))
            out.append(model(x.to(detectors.device())).float().cpu().numpy())
    if detectors.device() == "mps":
        torch.mps.empty_cache()
    return np.concatenate(out)


def spoof_prob(lg: np.ndarray) -> np.ndarray:
    e = np.exp(lg - lg.max(axis=1, keepdims=True))
    return e[:, 0] / e.sum(axis=1)


def score(y16: np.ndarray, enrolled: np.ndarray | None) -> dict:
    """All three models on one 16 kHz clip."""
    v1, v3, torch = models()
    wins = jegan_windows(y16)
    a, b = logits(v1, wins), logits(v3, wins)
    m1, m3 = float(a[:, 1].min()), float(b[:, 1].min())
    ens = min(m1, m3)
    by = {(True, True): "Both", (True, False): "Spectra-AASIST", (False, True): "Spectra-AASIST3"}.get(
        (m1 < ENS_AT, m3 < ENS_AT), "None")
    out = {"seconds": round(len(y16) / SR, 1), "today_p": round(shield_today(v1, torch, y16), 4), "windows": len(wins),
           "v1_min": round(m1, 3), "v3_min": round(m3, 3), "ens_min": round(ens, 3),
           "max_spoof": round(float(max(spoof_prob(a).max(), spoof_prob(b).max())), 4), "flagged_by": by}
    if enrolled is not None:
        out["sim"] = round(float(detectors.voice_similarity(y16, enrolled)), 3)
    return out


def cut(y: np.ndarray, sr: int, target: float = 10.0, lo: float = 7.0) -> np.ndarray:
    """About `target` seconds, ending in the quietest 20 ms between `lo` and `target` (not mid-word)."""
    if len(y) <= int(target * 1.15 * sr):
        return y
    f = int(0.02 * sr)
    seg = y[int(lo * sr): int(target * sr)]
    n = len(seg) // f
    i = int(np.argmin((seg[: n * f].reshape(n, f) ** 2).mean(axis=1)))
    out = y[: int(lo * sr) + i * f + f // 2].copy()
    ramp = int(0.03 * sr)
    out[-ramp:] *= np.linspace(1, 0, ramp)
    return out


def load16(rel: str) -> tuple[np.ndarray, int]:
    path = SAMPLES / rel
    if path.suffix.lower() == ".m4a":                    # decode with macOS afconvert into the private work folder
        WORK.mkdir(parents=True, exist_ok=True)
        wav = WORK / (path.stem + ".wav")
        subprocess.run(["afconvert", "-f", "WAVE", "-d", "LEI16", str(path), str(wav)], check=True)
        path = wav
    y, sr = read_any(path)
    return np.asarray(y, dtype=np.float32), sr


def enrolments() -> dict[str, np.ndarray]:
    """Voices on file: Pavithra's 31 s recording; Pooja's recording after the part the Game plays."""
    y, sr = load16("genuine voice - pavi.mp3")
    out = {"pavithra": resample(y, sr, SR).astype(np.float32)}
    y, sr = load16("genuine voice - pooja.ogg")
    y24 = tidy(resample(y, sr, 24_000), 24_000)
    out["pooja"] = resample(y24[len(cut(y24, 24_000)):], 24_000, SR).astype(np.float32)
    return out


HOLDER_NAME = {"pavithra": "Pavithra", "pooja": "Pooja"}


def main() -> None:
    t0 = time.time()
    fresh = "--fresh" in sys.argv
    if fresh and CACHE.exists():
        CACHE.rename(CACHE.with_suffix(".previous.json"))         # keep the last run for comparison
    cache = json.loads(CACHE.read_text()) if CACHE.exists() else {}
    check = {"clips": 0, "max_diff": 0.0}                         # Shield today vs the product's detector
    save = lambda: CACHE.write_text(json.dumps(cache))  # noqa: E731
    print("Loading Spectra-AASIST, Spectra-AASIST3 and TitaNet ...", flush=True)
    models()
    enrol = enrolments()
    clips = manifest()

    # 1. The full table: every file, clean and phone line. The voiceprint is left out where the clip is the enrolment.
    for c in clips:
        for ch in ("clean", "phone"):
            key = f"{c['path']}|{ch}"
            if key in cache:
                continue
            y, sr = load16(c["path"])
            y16 = resample(y, sr, SR).astype(np.float32)
            if ch == "phone":
                y16 = telephone(y16).astype(np.float32)
            holder = c["holder"] if c["holder"] and c["holder"] != "pooja" else None   # Pooja: game cut only
            cache[key] = score(y16, enrol[holder] if holder else None)
            if fresh and len(y16) <= 60 * SR:                    # the product's own function, on the same audio
                diff = abs(detectors.synthetic_probability(y16) - cache[key]["today_p"])
                check = {"clips": check["clips"] + 1, "max_diff": max(check["max_diff"], round(diff, 5))}
            save()
            s = cache[key]
            print(f"{time.time() - t0:6.0f}s {ch:5s} {c['path'][:44]:44s} today {s['today_p']:6.1%}  ens {s['ens_min']:7.2f}"
                  f" ({s['flagged_by']})" + (f"  vp {s['sim']:.2f}" if "sim" in s else ""), flush=True)

    # 2. Game clips: cut, loudness-matched, encoded, scored on exactly that audio.
    SITE.mkdir(parents=True, exist_ok=True)
    WORK.mkdir(parents=True, exist_ok=True)
    game = {}
    for c in clips:
        if not c["id"]:
            continue
        y, sr = load16(c["path"])
        y24 = cut(tidy(resample(y, sr, 24_000), 24_000), 24_000)
        wav, m4a = WORK / f"{c['id']}.wav", SITE / f"{c['id']}.m4a"
        sf.write(wav, y24, 24_000)
        subprocess.run(["afconvert", "-f", "m4af", "-d", "aac", "-b", "64000", str(wav), str(m4a)], check=True)
        key = f"{c['path']}|game"
        if key not in cache:
            cache[key] = score(resample(y24, 24_000, SR).astype(np.float32), enrol.get(c["holder"]))
            save()
        game[c["id"]] = item(c, cache[key], c["id"] + ".m4a")
        print(f"game {c['id']:24s} {game[c['id']]['seconds']:5.1f} s  {m4a.stat().st_size / 1e3:4.0f} KB", flush=True)

    # 3. The four demo-call callers in the Game: the ensemble on their quiz clip (same cut as Test your ears).
    quiz_extra = {}
    for cid, maker in QUIZ_MAKER.items():
        key = f"quiz:{cid}|game"
        if key not in cache:
            call = load_call(cid)
            turns = [t for t in call["turns"] if t["speaker"] == "caller" and t.get("scores") and t.get("audio_span")]
            turn = next((t for t in turns if t["audio_span"][1] >= 5.0), turns[-1])
            y, sr = load_wav(str(DATA / call["audio"]["caller"]))
            y = resample(y, sr, SR)[: int(turn["audio_span"][1] * SR)]
            cache[key] = score(np.asarray(y, dtype=np.float32), None)
            save()
        s = cache[key]
        name, what = MAKERS[maker]
        quiz_extra[cid] = {"maker": name, "makerWhat": what, **ens_fields(s)}

    # 4. Every voice, playable on the Evidence page: the Game clips reuse their file, the others get a v2_* excerpt.
    everyone = []
    for c in clips:
        cid = c["id"] or clip_name(c["path"])
        m4a = SITE / f"{cid}.m4a"
        if not c["id"] and (fresh or not m4a.exists()):
            y, sr = load16(c["path"])
            wav = WORK / f"{cid}.wav"
            sf.write(wav, cut(tidy(resample(y, sr, 24_000), 24_000), 24_000), 24_000)
            subprocess.run(["afconvert", "-f", "m4af", "-d", "aac", "-b", "64000", str(wav), str(m4a)], check=True)
        everyone.append(public_row(c, cid, cache))
    print(f"all voices: {len(everyone)} playable clips in {SITE.name}", flush=True)

    rows = table(clips, cache)
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    if fresh:
        RUNLOG.write_text(json.dumps({"date": now, "seconds": round(time.time() - t0), "device": detectors.device(),
                                      "product_check": check}, indent=1) + "\n")
    run = json.loads(RUNLOG.read_text()) if RUNLOG.exists() else {"date": now}
    LIBRARY.write_text(json.dumps({"generated": now,
                                   "thresholds": {"today": TODAY_AT, "ensemble": ENS_AT, "ensembleSafe": ENS_SAFE_AT,
                                                  "match": MATCH_AT},
                                   "rounds": ROUNDS, "clips": game, "quizExtra": quiz_extra,
                                   "all": {"run": run, "rows": everyone}}, indent=1) + "\n")
    write_table(rows)
    print(f"library.json: {len(game)} game clips, {len(ROUNDS)} rounds; table: {len(rows)} files ({time.time() - t0:.0f} s)"
          + (f"; product check on {check['clips']} clips, max difference {check['max_diff']}" if fresh else ""))


RUNLOG = OWN / "voice_library_run.json"


def clip_name(path: str) -> str:
    """A site file name Code.gs serves: v2_ + lowercase letters, digits and underscores."""
    return "v2_" + re.sub(r"_+", "_", re.sub(r"[^a-z0-9]", "_", Path(path).with_suffix("").as_posix().lower())).strip("_")


def public_who(who: str) -> str:
    """Teammates are not named on the site (the director's rule): 'a teammate'."""
    who = re.sub(r"of (Pavithra|Pooja|Jegan)( \(teammate\))?", "of a teammate", who)
    return re.sub(r"(Pavithra|Pooja|Jegan) \(teammate\)", "A teammate", who)


def public_row(c: dict, cid: str, cache: dict) -> dict:
    """One voice for the Evidence page: scores on the whole recording, clean and through the phone line."""
    name, what = MAKERS[c["maker"]]

    def ch(s: dict) -> dict:
        return {"p": s["today_p"], "today": s["today_p"] >= TODAY_AT, "ensMin": s["ens_min"], "ens": s["ens_min"] < ENS_AT,
                "ensSafe": s["ens_min"] < ENS_SAFE_AT, "ensSpoof": s["max_spoof"], "by": s["flagged_by"]}
    cl, ph = cache[f"{c['path']}|clean"], cache[f"{c['path']}|phone"]
    out = {"file": cid + ".m4a", "truth": c["truth"], "maker": name, "makerKey": c["maker"], "makerWhat": what,
           "who": public_who(c["who"]), "seconds": cl["seconds"], "inGame": bool(c["id"]),
           "clean": ch(cl), "phone": ch(ph)}
    if "sim" in cl:
        out.update({"sim": cl["sim"], "match": cl["sim"] >= MATCH_AT})
    return out


def ens_fields(s: dict) -> dict:
    return {"ensMin": s["ens_min"], "ensAI": s["ens_min"] < ENS_AT, "ensSpoof": s["max_spoof"],
            "ensText": f"{s['max_spoof']:.0%}", "ensBy": s["flagged_by"]}


def item(c: dict, s: dict, file: str) -> dict:
    """One Game caller, in the same shape as a Test your ears quiz item plus the maker and the ensemble."""
    name, what = MAKERS[c["maker"]]
    ai = c["truth"] == "ai"
    p, holder = s["today_p"], c["holder"]
    out = {"id": c["id"], "file": file, "seconds": s["seconds"], "ai": ai, "maker": name, "makerWhat": what,
           "truth": ("an AI voice clone" if c["maker"] in ("app_clone", "elevenlabs_clone") else "an AI-generated voice")
           if ai else "a real human", "source": c["who"], "p": p, "pText": f"{p:.0%}", "shieldAI": p >= TODAY_AT,
           **ens_fields(s)}
    if holder:
        sim = s["sim"]
        out.update({"holder": HOLDER_NAME[holder], "sim": sim, "simText": f"{sim:.2f}", "match": sim >= MATCH_AT})
    out["explain"] = explain(out)
    out["call"] = similar_call(c)
    return out


def similar_call(c: dict) -> str:
    """The live-demo call closest to this clip (the Game's "Watch a call like this" link)."""
    if c["truth"] == "ai":
        if c["holder"] == "pavithra":
            return "team_clone"                     # a clone of Pavithra: her clone call
        return "voice_clone" if c["maker"] == "elevenlabs_clone" else "ai_negotiator"
    return "team_real" if c["holder"] == "pavithra" else "genuine_customer"


def explain(q: dict) -> str:
    who = q.get("holder")
    vp = ""
    if who:
        vp = (f" The voiceprint matches {who}'s voice on file ({q['simText']})." if q["match"] else
              f" The voiceprint says it isn't {who} ({q['simText']}), so Shield would ask a check." if q["sim"] <= NOT_HOLDER_AT
              else f" The voiceprint is close to {who}'s but not confirmed ({q['simText']}), so Shield would ask one quick check.")
    t, e = q["shieldAI"], q["ensAI"]
    if q["ai"]:
        if t and e:
            s = f"Both detectors hear synthetic speech (today {q['pText']}, ensemble {q['ensText']})."
        elif e:
            s = f"Today's detector is fooled ({q['pText']} synthetic), but the upgraded ensemble catches it ({q['ensText']})."
        elif t:
            s = f"Today's detector catches it ({q['pText']}); the ensemble misses it ({q['ensText']})."
        else:
            s = (f"Both detectors are fooled (today {q['pText']}, ensemble {q['ensText']}). That's why Shield never relies "
                 "on one signal: the voiceprint and the account checks still stand in the way.")
        return s + vp
    if not t and not e:
        return "Both detectors hear a live human." + vp
    if e and not t:
        return (f"Today's detector hears a human, but the ensemble in testing wrongly flags it ({q['ensText']}): a false "
                "alarm, which is why the ensemble isn't in the product yet." + vp)
    return f"False alarm: a detector flags this real voice (today {q['pText']}, ensemble {q['ensText']})." + vp


def table(clips: list[dict], cache: dict) -> list[dict]:
    rows = []
    for c in clips:
        cl, ph = cache[f"{c['path']}|clean"], cache[f"{c['path']}|phone"]
        rows.append({"file": c["path"], "truth": c["truth"], "made_by": MAKERS[c["maker"]][0], "what": c["who"],
                     "seconds": cl["seconds"], "windows": cl["windows"],
                     "today_p_clean": cl["today_p"], "today_p_phone": ph["today_p"],
                     "aasist_min": cl["v1_min"], "aasist3_min": cl["v3_min"], "ens_min_clean": cl["ens_min"],
                     "max_spoof_clean": cl["max_spoof"], "flagged_by_clean": cl["flagged_by"],
                     "ens_min_phone": ph["ens_min"], "flagged_by_phone": ph["flagged_by"],
                     "voiceprint": cl.get("sim", ""), "in_game": c["id"] or ""})
    return rows


def write_table(rows: list[dict]) -> None:
    with open(OWN / "voice_library_results.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    lines = ["| File | Truth | Made by | s | Today clean | Today phone | Ensemble clean (worst logit, flagged by) | "
             "Ensemble phone | Voiceprint |", "|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        lines.append(f"| {r['file']} | {r['truth']} | {r['made_by']} | {r['seconds']} | {r['today_p_clean']:.0%} | "
                     f"{r['today_p_phone']:.0%} | {r['ens_min_clean']:.2f} ({r['flagged_by_clean']}) | "
                     f"{r['ens_min_phone']:.2f} ({r['flagged_by_phone']}) | {r['voiceprint']} |")
    (OWN / "voice_library_results.md").write_text("\n".join(lines) + "\n")


if __name__ == "__main__":
    main()
