"""Entry point for LangGraph Studio (`langgraph dev`): the two agent graphs, with the repo on the import path."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import shield_agents  # noqa: E402,F401  (puts the repo, with vshield/ and data/, on the import path)
from shield_agents.graph import graph as call_guardian  # noqa: E402
from shield_agents.learning import graph as learning_loop  # noqa: E402

__all__ = ["call_guardian", "learning_loop"]
