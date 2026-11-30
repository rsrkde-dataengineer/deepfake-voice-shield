# Deepfake Voice Shield: phase 1 agents

Three agents and a rules orchestrator screen callers **at the IVR**, before an agent answers (LangGraph, traced in
LangSmith). Built on the verified Shield engine in `../vshield`; the original app is unchanged.

```
IVR API → Orchestrator → Synthetic Voice Agent (Spectra-AASIST) → [Similarity Agent (NVIDIA TitaNet)]
        → Recommendation Agent (decision table + optional LLM story) → handoff to the care agent
```

> **Models measure. Rules decide. The LLM explains. People approve.**

## Quick start

```bash
cd agentic
uv venv --python 3.12 .venv && uv pip install --python .venv/bin/python -r requirements.txt
.venv/bin/python -m shield.run                 # all seven demo calls
.venv/bin/python -m shield.run voice_clone     # one call, step by step
.venv/bin/streamlit run ui/app.py              # browser view
.venv/bin/uvicorn shield.api:app --port 8080   # the IVR API
.venv/bin/python -m pytest -q                  # 23 tests
```

**[RUNBOOK.md](RUNBOOK.md)** has setup, every command, the demo script, settings, live models and troubleshooting.
**[DESIGN.md](DESIGN.md)** has the design: agents, decision table, guardrails, LangGraph and GCP/GKE.

## Files

```
shield/
  api.py            the IVR API (FastAPI): POST /ivr/screen, GET /health
  graph.py          the LangGraph graph + screen()
  agents/           orchestrator.py (IVR intake + routing), voice.py (Synthetic + Similarity), recommendation.py
  policy.py         thresholds and the decision table (rules decide)
  ivr.py            IVR menu, screened options, the 15-second sample
  models.py         stored model scores, or the live models on a WAV
  llm.py            optional LLM (any LangChain provider), JSON answers, failures fall back to the template
  run.py            terminal runner
ui/app.py           Streamlit view
data/ivr_samples.json   real model scores for each demo call's 15 s sample (scripts/score_ivr_samples.py)
docs/               Shield_phase1_architecture.drawio, Shield_phase1.xlsx, Shield_phase1_slides.pptx, img/, build/
studio.py, langgraph.json   LangGraph Studio
```

Phase 2-3 (in-call checks, learning loop) is the 8-agent version: `git checkout agentic-8-agent-snapshot`.
