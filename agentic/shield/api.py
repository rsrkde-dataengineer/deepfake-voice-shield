"""The IVR API: what the IVR platform calls after the caller picks an option and gives a voice sample.

    .venv/bin/uvicorn shield.api:app --port 8080
    curl -s localhost:8080/ivr/screen -H 'content-type: application/json' -d '{"call_id": "voice_clone"}'
    curl -s localhost:8080/ivr/screen -H 'content-type: application/json' \
         -d '{"account_id": "ACC-1003", "option": 7, "audio_path": "/abs/path/sample.wav"}'      # live models

Docs at http://localhost:8080/docs.
"""
from __future__ import annotations

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from vshield.session import list_calls

from . import ivr, models
from .graph import screen

app = FastAPI(title="Deepfake Voice Shield - IVR API (phase 1)", version="1.0")


class ScreenRequest(BaseModel):
    call_id: str | None = Field(None, description="Replay a demo call (stored model scores)")
    account_id: str | None = Field(None, description="Live: the account the caller claims")
    option: int = Field(7, description="Live: the IVR option the caller pressed")
    audio_path: str | None = Field(None, description="Live: path to the caller's WAV sample (about 15 s)")
    transcript: str = Field("", description="Live: what the caller said (from the IVR's ASR), optional")
    ani: str = Field("", description="Live: caller ID")


@app.get("/health")
def health() -> dict:
    return {"ok": True, "live_models": models.live_available(), "screened_options": sorted(ivr.SCREENED),
            "demo_calls": list_calls()}


@app.post("/ivr/screen")
def ivr_screen(req: ScreenRequest) -> dict:
    if req.call_id:
        if req.call_id not in list_calls():
            raise HTTPException(404, f"unknown demo call {req.call_id}")
        state = screen(req.call_id, tags=["api"])
    else:
        if not (req.account_id and req.audio_path):
            raise HTTPException(422, "give call_id, or account_id + audio_path")
        if not models.live_available():
            raise HTTPException(503, "live models not installed here: use the ML venv (RUNBOOK.md) or a call_id")
        state = screen(request=req.model_dump(), tags=["api", "live"])
    return {"action": state["decision"]["action"], "outcome": state["decision"]["outcome"],
            "label": state["decision"]["label"], "next_step": state["decision"]["next_step"],
            "evidence": state["decision"]["evidence"], "story": state["recommendation"]["story"],
            "handoff_card": state["recommendation"]["card"], "trust_token": state["recommendation"]["trust_token"],
            "agents": [t["agent"] for t in state["trace"]]}
