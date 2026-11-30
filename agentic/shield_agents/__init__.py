"""Deepfake Voice Shield, agentic edition.

A team of agents (LangGraph + LangChain tools) built on the verified Shield engine in ../vshield. The agents decide what
to look at, what to ask next and what to hand over; the scoring stays in the same deterministic, tested code.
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
