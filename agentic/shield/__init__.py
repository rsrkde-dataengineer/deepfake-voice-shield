"""Deepfake Voice Shield, phase 1: three agents behind the IVR.

IVR API -> Orchestrator -> Synthetic Voice Agent (Spectra-AASIST) -> [Similarity Agent (NVIDIA TitaNet)]
        -> Recommendation Agent (rules decide, optional LLM writes the story) -> handoff to the care agent.
"""
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]          # the deepfake-voice-shield repo (holds vshield/ and data/)
AGENTIC = Path(__file__).resolve().parents[1]       # this folder
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

try:                                 # agentic/.env: LangSmith keys and the optional LLM (see .env.example)
    from dotenv import load_dotenv
    load_dotenv(AGENTIC / ".env")
except ImportError:
    pass
