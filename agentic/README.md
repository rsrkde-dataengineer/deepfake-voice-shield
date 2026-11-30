# Deepfake Voice Shield: agentic edition

Shield as a **team of AI agents** (LangGraph + LangChain tools, traced in LangSmith) that guards a Customer Care call
from the IVR to the handoff and learns after every call. It is built on the verified Shield engine in `../vshield`
and reproduces the seven verified outcomes **turn for turn** (tests prove it). Nothing in the original app changes.

> **Models measure. Rules decide. Agents coordinate and explain. People approve.**

## Run it (from this folder)

```bash
cd agentic
.venv/bin/python -m shield_agents.run                    # all 7 calls, one table
.venv/bin/python -m shield_agents.run voice_clone        # one call, agent by agent
.venv/bin/python -m shield_agents.run voice_clone --approve      # you approve the fraud transfer (human in the loop)
.venv/bin/python -m shield_agents.run human_negotiator --off voice_forensics   # what breaks without an agent
.venv/bin/python -m shield_agents.ablation               # switch each agent off, replay all calls -> reports/ablation.json
.venv/bin/python -m shield_agents.learning --approve     # the learning loop, with the model-risk sign-off
.venv/bin/streamlit run ui/app.py                        # browser view of the agents at work
.venv/bin/python -m pytest -q                            # 26 tests
```

**First time on another Mac:**

```bash
uv venv --python 3.12 agentic/.venv
uv pip install --python agentic/.venv/bin/python -r agentic/requirements.txt
```

### See it in LangSmith

1. Copy `.env.example` to `.env` (git-ignored).
2. Set `LANGSMITH_TRACING=true` and `LANGSMITH_API_KEY=...` (smith.langchain.com, Settings, API keys).
3. Run any command above. Each call appears as a run named "Call Guardian: <call>" in the project
   `deepfake-voice-shield`, with every agent, every tool call (inputs and outputs) and every LLM call.

**LangGraph Studio** (a visual graph you can step through): run `.venv/bin/langgraph dev`, then open the Studio link it
prints. Pick `call_guardian` and give the input `{"call_id": "voice_clone"}`. Studio needs a LangSmith login.

### Optional LLM

With no LLM, every agent runs on rules and nothing leaves the machine. To try the LLM steps, set `SHIELD_LLM` in `.env`,
for example `anthropic:claude-opus-5-5` with `ANTHROPIC_API_KEY`. Any LangChain provider works: Vertex AI, NVIDIA NIM,
OpenAI, or Ollama locally. Use only an LLM approved by the Tech Coach.

The LLM does three things:

- **Call Guardian:** picks the next action from the Arbiter's allowed list and phrases the hint.
- **Conversation Analyst:** extracts cues. They are advisory, and each must quote the transcript or it's dropped.
- **Scribe:** writes a three-sentence summary. It must state the same risk % and action, or it's rejected.

The LLM never sets the risk. The tests run a fake LLM that gives good, unsafe and broken answers, and prove the
guardrails hold.

## The agents

| Agent | Kind | Job | Wraps |
|---|---|---|---|
| Gatekeeper | Rules + lookups | Starting risk before answer, high-risk request flag, routing | `vshield/signals/context.py` |
| Voice Forensics | 2 ML models | Synthetic? (Spectra-AASIST) The holder? (NVIDIA TitaNet) | `vshield/detectors.py`, `signals/` |
| Conversation Analyst | Rules (+ LLM cues) | Bot timing, playbook, pressure, AI disclosure | `vshield/signals/behavior.py` |
| Verifier | Rules | Liveness phrase, account-history question, owner's tap | `vshield/challenge.py`, `identity.py` |
| Concierge | Consent flow | Supervised front door for disclosed AI assistants | AUTHORIZED_AGENT path |
| Risk Arbiter | Rules, **not an LLM** | Risk %, verdict, allowed actions; veto | `vshield/fusion.py` |
| Call Guardian | Orchestrator (+ LLM) | Next best action, one-line hint, asks a person to approve | suggestion logic |
| Scribe | Generator (+ LLM) | Handoff card, trust token, fraud referral | `vshield/handoff.py` |
| Learning loop (4) | Offline | Outcomes, calibration, red team, champion/challenger | `reports/eval.json` |

**Evidence that each one matters** (`python -m shield_agents.ablation`): switch any single agent off and at least one
of the seven calls goes wrong or degrades.

- **Voice Forensics off:** the bill negotiator is missed, and no customer can ever be verified.
- **Conversation Analyst off:** a customer's AI assistant is sent to Fraud.
- **Verifier off:** a genuine customer is held, and the impersonators are not escalated.
- **Supervisor off:** a genuine customer is held.
- **Gatekeeper off:** a SIM change goes through without the required liveness check.
- **Concierge off:** the assistant can never get consent.
- **Scribe off:** every transfer re-verifies.

## Files

```
shield_agents/
  registry.py      the agent catalogue: one source of truth for code, Excel, diagrams, slides
  state.py         shared call state (LangGraph)
  tools.py         LangChain tools wrapping ../vshield (JSON in/out, visible in LangSmith)
  agents/          one file per agent (+ human_review: the approval interrupt)
  graph.py         the Call Guardian graph: pre-answer, per-turn fan-out/fan-in, approval, handoff
  learning.py      the learning-loop graph (offline agents + sign-off)
  ablation.py      what each agent is worth
  business.py      sizing, run cost on GKE, payback under stress
  llm.py           optional LLM (any LangChain provider), JSON-only answers, failures fall back to rules
  run.py           the terminal runner
ui/app.py          Streamlit view
studio.py, langgraph.json   LangGraph Studio entry
DESIGN.md          the architecture: agents, flow, state, guardrails, learning loop, GCP/GKE production design
docs/              Shield_agentic_architecture.drawio (HLD, LLD, runtime, GKE, learning loop),
                   Shield_agents.xlsx (agents, ablation, coverage, guardrails, sizing & cost, challenges, roadmap),
                   Shield_agentic_slides.pptx (2 slides for the SVP deck), img/ (PNG previews), build/ (generators)
reports/           ablation.json, learning_report.md (generated)
```

Rebuild the documents after changing the agents:

```bash
.venv/bin/python -m shield_agents.ablation
.venv/bin/python docs/build/excel_gen.py
.venv/bin/python docs/build/drawio_gen.py
(cd docs/build && node slides.js)
```

## Honest limits

- **Calls are replayed, not live.** Turns are scripted with timestamps, and the voice-model scores were stored from
  real audio. Streaming ASR and a live audio fork are the production path (`DESIGN.md` §7).
- **The evaluation is small and clean.** It uses read speech through a simulated G.711 phone line, from known
  generators. Today's detector caught 1 of 32 modern commercial AI voices; that is why Shield layers its checks.
- **The challenger isn't proven yet.** Jegan's ensemble is in shadow only, because its result is in-sample and
  AASIST3 needs Tech Coach approval.
- **Several inputs are simulated:** caller ID, CTI and the customer's phone push. The accounts are fictional and use
  555 numbers.
