# Runbook: Deepfake Voice Shield, phase 1

Everything you need to set up, run, demo and troubleshoot the phase-1 agents. Commands run from the `agentic/`
folder unless they say otherwise.

## 1. Get the code (office laptop)

```bash
git clone https://github.com/rsrkde-dataengineer/deepfake-voice-shield.git    # or, if you have it: git fetch
cd deepfake-voice-shield
git checkout agentic-shield && git pull
cd agentic
```

The 8-agent version (the phase 2-3 target) is in the tag `agentic-8-agent-snapshot`.

## 2. One-time setup (about 2 minutes)

Needs Python 3.12 and [uv](https://docs.astral.sh/uv/) (`curl -LsSf https://astral.sh/uv/install.sh | sh`).

```bash
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python -r requirements.txt
cp .env.example .env          # optional: LangSmith keys, LLM, pilot settings (section 6)
.venv/bin/python -m pytest -q # expect: 49 passed
```

No GPU, torch or model download is needed: the agents use the model scores stored in `data/ivr_samples.json`
(real Spectra-AASIST and TitaNet runs on each demo call's audio). Live models: section 7.

## 3. Run it

| What | Command |
|---|---|
| All seven demo calls on the three paths, one table | `.venv/bin/python -m shield.run` |
| One call, voice IVR (path A), agent by agent, with the card | `.venv/bin/python -m shield.run voice_clone` |
| The caller says only 3 s in the voice IVR (path C) | `.venv/bin/python -m shield.run voice_clone --short` |
| Keypad IVR (path B) | `.venv/bin/python -m shield.run voice_clone --keypad` |
| The raw decision as JSON | `.venv/bin/python -m shield.run voice_clone --json` |
| Browser view | `.venv/bin/streamlit run ui/app.py` → http://localhost:8501 |
| The IVR API | `.venv/bin/uvicorn shield.api:app --port 8080` → docs at http://localhost:8080/docs |
| LangGraph Studio (visual graph) | `.venv/bin/langgraph dev` → open the Studio link; graph `ivr_screen`, input `{"call_id": "voice_clone"}` |
| Tests | `.venv/bin/python -m pytest -q` |

Demo calls: `genuine_customer`, `genuine_new_number`, `voice_clone`, `human_impersonator`, `ai_negotiator`,
`human_negotiator`, `ai_assistant`.

Call the API like the IVR and the contact centre would:

```bash
curl -s localhost:8080/health
# voice IVR, sure: decided in one call (status "decided")
curl -s localhost:8080/ivr/screen -H 'content-type: application/json' -d '{"call_id": "ai_negotiator"}'
# keypad IVR: status "check_with_agent", action CHECKING, a screen_id ...
curl -s localhost:8080/ivr/screen -H 'content-type: application/json' -d '{"call_id": "voice_clone", "ivr_type": "keypad"}'
# ... then the contact centre sends the first 15 s with the agent (demo: stored audio)
curl -s localhost:8080/call/screen -H 'content-type: application/json' -d '{"screen_id": "<screen_id>"}'
```

Short IVR answer: `{"call_id": "voice_clone", "ivr_seconds": 3}`. Live: `{"account_id", "option", "ivr_type",
"audio_path"}`, then `{"screen_id", "agent_audio_path"}`.

## 4. Expected results (the tests assert these)

The same action on all three paths (21 of 21); only where Shield decides changes: path A in the IVR, paths B and C
with the agent. Spoof and voiceprint are the 15 s IVR answer.

| Call | Spoof | Voiceprint | Agents that run (path A) | Action |
|---|---|---|---|---|
| genuine_customer | 2 % | 0.89 | Synthetic + Similarity + Recommendation | PROCEED |
| genuine_new_number | 4 % | 0.85 | Synthetic + Similarity + Recommendation | PROCEED |
| voice_clone | 97 % | skipped | Synthetic + Recommendation | ESCALATE |
| human_impersonator | 3 % | -0.06 | Synthetic + Similarity + Recommendation | VERIFY |
| ai_negotiator | 99 % | skipped | Synthetic + Recommendation | ESCALATE |
| human_negotiator | 1 % | 0.01 | Synthetic + Similarity + Recommendation | VERIFY |
| ai_assistant | 98 % | skipped | Synthetic + Recommendation | CONSENT |

## 5. A 3-minute demo script

1. `python -m shield.run`: the table. "Three agents and a rules orchestrator. Seven callers, three IVR paths, the
   same right answers. Only the place changes: in the IVR when it can hear the caller, otherwise with the agent."
2. `python -m shield.run voice_clone`: "Voice IVR. The Synthetic Voice Agent says 97 % AI, so the clone is contained
   in the IVR: it never reaches an agent. No credits, no SIM swap, and we never hang up."
   Then `--keypad`: "Keypad IVR: nothing to hear in the IVR, so Shield listens to the first 15 seconds with the
   agent; the card says CHECKING, then turns red." And `--short`: "The caller said 3 seconds: too little to judge,
   so Shield listens longer with the agent."
3. `SHIELD_ALWAYS_SIMILARITY=1 .venv/bin/python -m shield.run voice_clone`: "Why synthetic first? The clone
   *matches* the voiceprint at 0.79. A voiceprint-only system would have let it in."
4. `python -m shield.run human_negotiator`: "The mirror image: a real human (1 % spoof), so only the voiceprint
   (0.01) catches him. VERIFY: push to the real owner's phone."
5. `python -m shield.run genuine_customer`: "The genuine customer is verified at the IVR. The trust token travels
   with any transfer, so nobody asks again: that is the 60-90 seconds per transfer in the business case."
6. Optional: the browser view (`streamlit run ui/app.py`) or LangSmith, to show each agent as a traced step.

## 6. Settings (`agentic/.env`)

| Variable | Default | Meaning |
|---|---|---|
| `LANGSMITH_TRACING` | `false` | `true` sends every run to LangSmith |
| `LANGSMITH_API_KEY` | - | smith.langchain.com → Settings → API Keys (the old key from TripManager is revoked: create a new one) |
| `LANGSMITH_PROJECT` | `deepfake-voice-shield` | where the runs appear (named "Shield IVR screen: <call>") |
| `SHIELD_LLM` | empty | optional story writer, e.g. `anthropic:claude-opus-5-5` + `ANTHROPIC_API_KEY`. Tech Coach approval first |
| `SHIELD_SCREEN_OPTIONS` | `all` | which IVR options are screened. The pilot is `7` (save desk); others get STANDARD |
| `SHIELD_ALWAYS_SIMILARITY` | `0` | `1` also runs TitaNet for clear AI voices (evidence only; the decision doesn't change) |

## 7. Live models on your own audio (optional, Mac with the ML venv)

The live path runs Spectra-AASIST and TitaNet on a WAV file. It needs the ML venv from the main project
(`../.venv-ml`, see the main README), plus this folder's agent packages:

```bash
uv pip install --python ../.venv-ml/bin/python langgraph langchain-core rich python-dotenv fastapi uvicorn
../.venv-ml/bin/python -m shield.run --live ACC-1003 ../data/audio/voice_clone_caller.wav --option 2
../.venv-ml/bin/uvicorn shield.api:app --port 8080     # then POST /ivr/screen and /call/screen (section 3)
```

`--live ACCOUNT IVR_WAV [AGENT_WAV] [--option N]` runs the IVR check on the first WAV and, if needed, the agent check
on both; `--live ACCOUNT AGENT_WAV --keypad` runs the agent check only. Voiceprints: `../data/enrollment/`.
Only fictional accounts exist (ACC-1001 ... ACC-3004). Recording a real person needs their written consent.

Re-score the stored samples after changing audio or the sample length:
`../.venv-ml/bin/python scripts/score_ivr_samples.py`, then `pytest`.

## 8. Rebuild the design documents

```bash
.venv/bin/python docs/build/drawio_gen.py                       # docs/Shield_phase1_architecture.drawio
uv run --no-project --with playwright python docs/build/render_drawio.py \
    docs/Shield_phase1_architecture.drawio docs/img flow lld gke models   # PNGs (needs Chrome)
.venv/bin/python docs/build/excel_gen.py                         # docs/Shield_phase1.xlsx
(cd docs/build && npm ci && node slides.js)           # docs/Shield_phase1_slides.pptx
```

## 9. Troubleshooting

| Symptom | Fix |
|---|---|
| `zsh: command not found: claude` | Use the VS Code extension, or install the CLI: `curl -fsSL https://claude.ai/install.sh \| bash` |
| `No module named 'vshield'` | Run from `agentic/`; the package adds the repo root to the path itself |
| LangSmith `403 Forbidden` | The API key is revoked or wrong: create a new one |
| `live models not installed here` (API 503) | Use a `call_id`, or run from `../.venv-ml` (section 7) |
| Table text wraps in the terminal | Widen the window, or `COLUMNS=170 .venv/bin/python -m shield.run` |
| Port already in use | `--port 8090` (uvicorn), `--server.port 8502` (streamlit) |
| Story says "template" with an LLM set | The LLM answer failed the guardrail check or the call failed; see the trace line |

## 10. Limits to state when presenting

- Seven demo calls and a small read-speech evaluation (LibriSpeech, G.711 phone line, known generators). Not
  production accuracy. Today's detector caught only 1 of 32 modern commercial AI voices in our extra test, so the
  AASIST3 ensemble is the first phase-3 challenger.
- The IVR, caller ID, push notifications and accounts are simulated; accounts are fictional with 555 numbers.
- The samples are cut from each recorded call's caller audio (IVR answer = the first 15 s or 3 s; the agent check =
  the next 15 s); a real IVR and contact centre would record them live.
- The demo calls are clear even at 3 s, so "not sure" in the demo comes from a short IVR answer; the 50-70 % and
  weak-voiceprint cases are tested with set scores.
