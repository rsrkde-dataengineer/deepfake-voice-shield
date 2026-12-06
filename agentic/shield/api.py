"""The two integration points: the IVR, and the contact-centre platform once a care agent has the call.

    POST /ivr/screen   the IVR, after the caller picks an option. Voice IVR: with the caller's answer (audio_path).
                       Keypad IVR: no audio. Returns a decision (status "decided"), or status "check_with_agent" and a
                       screen_id when the IVR heard no voice or was not sure.
    POST /call/screen  the contact-centre platform, with the screen_id and the first 15 s of the caller's speech with
                       the agent (agent_audio_path). Returns the final decision.

    .venv/bin/uvicorn shield.api:app --port 8080
    curl -s localhost:8080/ivr/screen -H 'content-type: application/json' -d '{"call_id": "voice_clone", "ivr_type": "keypad"}'
    curl -s localhost:8080/call/screen -H 'content-type: application/json' -d '{"screen_id": "<from the first call>"}'

Docs at http://localhost:8080/docs. The pending screenings live in memory here; in production in Memorystore (60 min).
"""
from __future__ import annotations

import uuid
from typing import Literal

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from vshield.session import list_calls

from . import ivr, models
from .graph import screen

app = FastAPI(title="Deepfake Voice Shield - IVR and call API (phase 1)", version="1.1")
PENDING: dict[str, dict] = {}     # screen_id -> the IVR request, until the agent-call sample arrives


class ScreenRequest(BaseModel):
    call_id: str | None = Field(None, description="Replay a demo call (stored model scores)")
    ivr_type: Literal["voice", "keypad"] = Field("voice", description="voice: the caller speaks; keypad: touch-tone")
    ivr_seconds: float | None = Field(None, description="Demo: seconds the caller speaks in a voice IVR (3 = short)")
    account_id: str | None = Field(None, description="Live: the account the caller claims")
    option: int = Field(7, description="Live: the IVR option the caller pressed")
    audio_path: str | None = Field(None, description="Live, voice IVR: path to the caller's answer (WAV, about 15 s)")
    transcript: str = Field("", description="Live: what the caller said in the IVR (from the IVR's ASR), optional")
    ani: str = Field("", description="Live: caller ID")


class CallRequest(BaseModel):
    screen_id: str = Field(..., description="From POST /ivr/screen")
    agent_audio_path: str | None = Field(None, description="Live: the first 15 s of the caller's speech with the agent")
    agent_transcript: str = Field("", description="Live: what the caller said to the agent, optional")


def answer(state: dict, screen_id: str | None = None) -> dict:
    d = state["decision"]
    status = "check_with_agent" if d["action"] == "CHECKING" else "decided"
    out = {"status": status, "action": d["action"], "outcome": d["outcome"], "label": d["label"],
           "decided": d.get("where"), "path": d.get("path"), "route": d.get("route"), "next_step": d["next_step"],
           "evidence": d["evidence"], "story": state["recommendation"]["story"],
           "handoff_card": state["recommendation"]["card"], "trust_token": state["recommendation"]["trust_token"],
           "agents": [t["agent"] for t in state["trace"]]}
    return out | ({"screen_id": screen_id} if screen_id else {})


def run(req: dict, upto: str) -> dict:
    if req.get("call_id"):
        return screen(req["call_id"], ivr_type=req["ivr_type"], ivr_seconds=req.get("ivr_seconds"), upto=upto,
                      tags=["api"])
    return screen(request=req, upto=upto, tags=["api", "live"])


@app.get("/health")
def health() -> dict:
    return {"ok": True, "live_models": models.live_available(), "screened_options": sorted(ivr.SCREENED),
            "ivr_types": list(ivr.IVR_TYPES), "demo_calls": list_calls()}


@app.post("/ivr/screen")
def ivr_screen(req: ScreenRequest) -> dict:
    body = req.model_dump()
    if req.call_id:
        if req.call_id not in list_calls():
            raise HTTPException(404, f"unknown demo call {req.call_id}")
    else:
        if not req.account_id or (req.ivr_type == "voice" and not req.audio_path):
            raise HTTPException(422, "give call_id, or account_id (+ audio_path for a voice IVR)")
        if req.ivr_type == "voice" and not models.live_available():
            raise HTTPException(503, "live models not installed here: use the ML venv (RUNBOOK.md) or a call_id")
    state = run(body, "ivr")
    if state["decision"]["action"] != "CHECKING":
        return answer(state)
    screen_id = uuid.uuid4().hex[:12]
    PENDING[screen_id] = body
    return answer(state, screen_id)


@app.post("/call/screen")
def call_screen(req: CallRequest) -> dict:
    body = PENDING.get(req.screen_id)
    if body is None:
        raise HTTPException(404, "unknown or expired screen_id")
    if not body.get("call_id"):
        if not req.agent_audio_path:
            raise HTTPException(422, "agent_audio_path is required for a live call")
        if not models.live_available():
            raise HTTPException(503, "live models not installed here: use the ML venv (RUNBOOK.md)")
    state = run(body | {"agent_audio_path": req.agent_audio_path, "agent_transcript": req.agent_transcript}, "call")
    PENDING.pop(req.screen_id, None)
    return answer(state)
