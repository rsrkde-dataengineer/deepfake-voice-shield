# Deepfake Voice Shield: phase 1 agents

Three agents and a rules orchestrator catch a deepfake voice **where Shield can hear the caller** (LangGraph, traced
in LangSmith): in the IVR when it is voice-based, otherwise in the first 15 seconds with the care agent, and in both
when the IVR is not sure. Built on the verified Shield engine in `../vshield`; the original app is unchanged.

```
A  Voice IVR, sure:      IVR check → decided in the IVR (an AI voice is contained there)
B  Keypad IVR:           no voice → agent check on the first 15 s with the care agent (contained during the call)
C  Voice IVR, not sure:  IVR check → agent check on everything heard (IVR answer + 15 s)

Each check: Orchestrator → Synthetic Voice Agent (Spectra-AASIST) → [Similarity Agent (NVIDIA TitaNet)]
            → Recommendation Agent (decision table + optional LLM story) → card for the care agent
```

> **Models measure. Rules decide. The LLM explains. People approve.**

## Quick start

```bash
cd agentic
uv venv --python 3.12 .venv && uv pip install --python .venv/bin/python -r requirements.txt
.venv/bin/python -m shield.run                 # all seven demo calls on the three paths
.venv/bin/python -m shield.run voice_clone     # one call, step by step (add --short or --keypad)
.venv/bin/streamlit run ui/app.py              # browser view
.venv/bin/uvicorn shield.api:app --port 8080   # the IVR and agent-call API
.venv/bin/python -m pytest -q                  # 49 tests
```

**[RUNBOOK.md](RUNBOOK.md)** has setup, every command, the demo script, settings, live models and troubleshooting.
**[DESIGN.md](DESIGN.md)** has the design: the three paths, agents, decision table, guardrails, LangGraph and GCP/GKE.

## Files

```
shield/
  api.py            FastAPI: POST /ivr/screen (the IVR), POST /call/screen (the agent call), GET /health
  graph.py          the LangGraph graph + screen()
  agents/           orchestrator.py (IVR + agent-call intake, routing), voice.py (Synthetic + Similarity),
                    recommendation.py
  policy.py         thresholds, the decision table, the three paths (rules decide)
  ivr.py            IVR menu, IVR types, screened options, the sample windows
  models.py         stored model scores, or the live models on a WAV
  llm.py            optional LLM (any LangChain provider), JSON answers, failures fall back to the template
  run.py            terminal runner
ui/app.py           Streamlit view
data/ivr_samples.json   real model scores for each demo call's first 15 s, 18 s and 30 s (scripts/score_ivr_samples.py)
docs/               Shield_phase1_architecture.drawio, Shield_phase1.xlsx, Shield_phase1_slides.pptx, img/, build/
studio.py, langgraph.json   LangGraph Studio
```

Phase 2-3 (in-call checks, learning loop) is the 8-agent version: `git checkout agentic-8-agent-snapshot`.
