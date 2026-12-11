"""Few-shot check: can a small detector trained on our own AI samples catch AI voices without flagging real people?

Features: frozen XLS-R 300M (facebook/wav2vec2-xls-r-300m, the self-supervised front end AASIST3 is built on), hidden
layers 4-8 averaged, mean + std pooled over each 4 s window, on the phone line (8 kHz G.711). Classifier: logistic
regression on those features (seconds to train). Every number is on audio the classifier never saw:
  1. Unseen tool (leave one maker out): train on every other maker, test on the held-out maker's voices.
     This is the real question: will it catch next month's new AI voice?
  2. Seen tools (5 folds, grouped by voice): other voices from the same makers are in training.
Real voices in training: LibriSpeech dev-clean (200 clips). False alarms are counted on LibriSpeech test-clean (120 clips,
speakers not in training) and on our own real conversational recordings (never in training).
Also in training: the project's dev-clean fakes (Chatterbox clones, Kokoro, macOS say).

    cd <repo> && PYTORCH_ENABLE_MPS_FALLBACK=1 .venv-ml/bin/python svp/fewshot_check.py
Writes <OWN>/fewshot_check.json and <OWN>/fewshot_check.md.
"""
import json
import sys
import time
from collections import defaultdict
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import voice_library as VL  # noqa: E402
from vshield import detectors  # noqa: E402
from vshield.audio import SR, load_wav, resample, telephone  # noqa: E402

EVAL = VL.REPO / "data" / "external" / "eval"
OUT = VL.OWN / "fewshot_check"
WIN, MAX_WINS, LAYERS = 4 * SR, 12, range(4, 9)
EVAL_KINDS = {"bonafide": "real", "enroll": "real", "chatterbox_clone": "ai", "kokoro": "ai", "macos_say": "ai"}


def windows(y: np.ndarray) -> list[np.ndarray]:
    if len(y) <= WIN:
        return [np.resize(y, WIN)]
    starts = list(range(0, len(y) - WIN + 1, WIN))
    if len(y) - (starts[-1] + WIN) >= SR:
        starts.append(len(y) - WIN)
    return [y[s:s + WIN] for s in starts[:MAX_WINS]]


class Embedder:
    def __init__(self):
        import torch
        from transformers import Wav2Vec2Model
        self.torch, self.dev = torch, detectors.device()
        self.model = Wav2Vec2Model.from_pretrained("facebook/wav2vec2-xls-r-300m").eval().to(self.dev)

    def __call__(self, y16: np.ndarray) -> np.ndarray:
        out = []
        with self.torch.no_grad():
            for w in windows(y16):
                x = (w - w.mean()) / (w.std() + 1e-7)
                hs = self.model(self.torch.tensor(x[None], dtype=self.torch.float32, device=self.dev),
                                output_hidden_states=True).hidden_states
                h = self.torch.stack([hs[i][0] for i in LAYERS]).mean(0)            # [frames, 1024]
                out.append(self.torch.cat([h.mean(0), h.std(0)]).cpu().numpy())
        return np.stack(out)


def group_of(c: dict) -> str:
    """Clips of the same voice stay in the same fold (Qwen reuses the same agents and customer)."""
    name = Path(c["path"]).name.lower()
    if c["maker"] == "qwen":
        for role in ("customer", "marcus", "sarah"):
            if role in name:
                return f"qwen:{role}"
    return c["path"]


def collect(embed) -> list[dict]:
    items = []
    for c in VL.manifest():
        if c["truth"] == "unknown":
            continue
        y, sr = VL.load16(c["path"])
        y16 = telephone(resample(y, sr, SR).astype(np.float32)).astype(np.float32)
        items.append({"set": "ours", "name": c["path"], "truth": c["truth"], "maker": c["maker"], "group": group_of(c),
                      "X": embed(y16)})
    for split in ("dev-clean", "test-clean"):
        for kind, truth in EVAL_KINDS.items():
            for f in sorted((EVAL / split / kind).glob("*.wav")):
                y, sr = load_wav(str(f))
                y16 = telephone(resample(y, sr, SR).astype(np.float32)).astype(np.float32)
                items.append({"set": split, "name": f"{split}/{kind}/{f.name}", "truth": truth, "maker": kind,
                              "group": f.name, "X": embed(y16)})
        print(f"embedded {split}", flush=True)
    return items


def fit(train: list[dict]):
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler
    X = np.concatenate([i["X"] for i in train])
    y = np.concatenate([[i["truth"] == "ai"] * len(i["X"]) for i in train])
    return make_pipeline(StandardScaler(), LogisticRegression(C=0.05, class_weight="balanced", max_iter=5000)).fit(X, y)


def prob(model, item: dict) -> float:
    return float(model.predict_proba(item["X"])[:, 1].mean())


def main() -> None:
    t0 = time.time()
    items = collect(Embedder())
    ours = [i for i in items if i["set"] == "ours"]
    ours_ai = [i for i in ours if i["truth"] == "ai"]
    our_real = [i for i in ours if i["truth"] == "real"]
    dev = [i for i in items if i["set"] == "dev-clean"]
    test_real = [i for i in items if i["set"] == "test-clean" and i["truth"] == "real"][:120]   # bonafide first
    test_fake = [i for i in items if i["set"] == "test-clean" and i["truth"] == "ai"]
    dev_train = [i for i in dev if i["truth"] == "ai" or "bonafide" in i["name"] or "enroll" in i["name"]]

    def false_alarms(model) -> dict:
        lib = [prob(model, i) for i in test_real]
        mine = {i["name"]: round(prob(model, i), 3) for i in our_real}
        return {"librispeech": sum(p >= 0.5 for p in lib), "librispeech_n": len(lib),
                "ours": sum(p >= 0.5 for p in mine.values()), "ours_n": len(mine), "ours_p": mine}

    res = {"unseen_tool": {}, "seen_tools": {}, "notes": __doc__}
    makers = sorted({i["maker"] for i in ours_ai})
    for m in makers:                                        # 1. leave one maker out
        model = fit(dev_train + [i for i in ours_ai if i["maker"] != m])
        held = [i for i in ours_ai if i["maker"] == m]
        ps = [prob(model, i) for i in held]
        res["unseen_tool"][m] = {"caught": sum(p >= 0.5 for p in ps), "n": len(held),
                                 "today": None, "false_alarms": false_alarms(model)}
        fa = res["unseen_tool"][m]["false_alarms"]
        print(f"unseen {VL.MAKERS[m][0]:24s} caught {res['unseen_tool'][m]['caught']:2d}/{len(held):2d}   false alarms: "
              f"LibriSpeech {fa['librispeech']}/{fa['librispeech_n']}, ours {fa['ours']}/{fa['ours_n']}", flush=True)

    from sklearn.model_selection import GroupKFold    # 2. seen tools, grouped by voice
    caught, per_maker, fas = 0, defaultdict(lambda: [0, 0]), []
    idx = np.arange(len(ours_ai))
    for tr, te in GroupKFold(n_splits=5).split(idx, groups=[i["group"] for i in ours_ai]):
        model = fit(dev_train + [ours_ai[k] for k in tr])
        for k in te:
            hit = prob(model, ours_ai[k]) >= 0.5
            caught += hit
            per_maker[ours_ai[k]["maker"]][0] += hit
            per_maker[ours_ai[k]["maker"]][1] += 1
        fas.append(false_alarms(model))
    res["seen_tools"] = {"caught": int(caught), "n": len(ours_ai), "per_maker": {k: v for k, v in per_maker.items()},
                         "false_alarms_librispeech": [f["librispeech"] for f in fas],
                         "false_alarms_ours": [f["ours"] for f in fas]}
    print(f"seen tools: caught {caught}/{len(ours_ai)}; false alarms per fold: LibriSpeech "
          f"{[f['librispeech'] for f in fas]} of {len(test_real)}, ours {[f['ours'] for f in fas]} of {len(our_real)}")

    model = fit(dev_train + ours_ai)                    # 3. trained on everything we have
    tf = [prob(model, i) for i in test_fake]
    res["all"] = {"test_clean_fakes_caught": sum(p >= 0.5 for p in tf), "test_clean_fakes_n": len(tf),
                  "false_alarms": false_alarms(model)}
    print(f"all data: test-clean fakes caught {res['all']['test_clean_fakes_caught']}/{len(tf)}; false alarms "
          f"{res['all']['false_alarms']}")

    # Shield today on the same voices (phone line), from the voice library run
    cache = json.loads(VL.CACHE.read_text())
    for m in makers:
        held = [i for i in ours_ai if i["maker"] == m]
        res["unseen_tool"][m]["today"] = sum(cache[f"{i['name']}|phone"]["today_p"] >= VL.TODAY_AT for i in held)
    res["seconds"] = round(time.time() - t0)
    OUT.with_suffix(".json").write_text(json.dumps(res, indent=1))
    lines = ["# Few-shot check: a small detector trained on our own samples", "",
             "Phone line. Every number is on clips the detector was not trained on.", "",
             "## 1. A tool it has never seen (leave one maker out)", "",
             "| Held-out maker | Voices | Shield today | Few-shot detector | False alarms, LibriSpeech | False alarms, our real |",
             "|---|---|---|---|---|---|"]
    for m, r in res["unseen_tool"].items():
        fa = r["false_alarms"]
        lines.append(f"| {VL.MAKERS[m][0]} | {r['n']} | {r['today']} | {r['caught']} | {fa['librispeech']} of "
                     f"{fa['librispeech_n']} | {fa['ours']} of {fa['ours_n']} |")
    s = res["seen_tools"]
    lines += ["", f"## 2. Tools it has seen (5 folds by voice): caught {s['caught']} of {s['n']}", "",
              f"False alarms per fold: LibriSpeech {s['false_alarms_librispeech']} of {len(test_real)}; our real voices "
              f"{s['false_alarms_ours']} of {len(our_real)}.", "",
              f"## 3. Trained on everything: new-speaker fakes (test-clean) caught {res['all']['test_clean_fakes_caught']} of "
              f"{res['all']['test_clean_fakes_n']}; false alarms {res['all']['false_alarms']}"]
    OUT.with_suffix(".md").write_text("\n".join(lines) + "\n")
    print(f"wrote {OUT.with_suffix('.md')} ({res['seconds']} s)")


if __name__ == "__main__":
    main()
