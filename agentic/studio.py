"""LangGraph Studio entry (langgraph dev): puts the repo on the path, then exposes the phase-1 graph."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import shield  # noqa: E402,F401
from shield.graph import graph as ivr_screen  # noqa: E402,F401
