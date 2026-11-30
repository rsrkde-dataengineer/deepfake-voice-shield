"""The optional LLM: any LangChain chat model, chosen with the SHIELD_LLM environment variable.

    SHIELD_LLM=anthropic:claude-opus-5-5      (needs ANTHROPIC_API_KEY)
    SHIELD_LLM=google_vertexai:<model>        (Vertex AI on GCP; pip install langchain-google-vertexai)
    SHIELD_LLM=nvidia:<model>                 (NVIDIA NIM; pip install langchain-nvidia-ai-endpoints)
    SHIELD_LLM=ollama:<model>                 (a local model)

Shield never needs it. Every LLM step has a rules fallback, the LLM never sets the risk, and every answer is validated
before anyone sees it (the guardrails live with each agent). Use only an LLM approved by the Tech Coach.
"""
from __future__ import annotations

import json
import os
import re
from functools import lru_cache
from typing import Any

from langchain_core.runnables import RunnableConfig


def describe() -> str:
    spec = os.getenv("SHIELD_LLM", "").strip()
    return spec if spec and spec.lower() not in {"none", "off"} else "none (rules fallback)"


@lru_cache(maxsize=1)
def _from_env():
    spec = os.getenv("SHIELD_LLM", "").strip()
    if not spec or spec.lower() in {"none", "off"}:
        return None
    from langchain.chat_models import init_chat_model
    kwargs = {"max_tokens": 4000} if spec.startswith("anthropic:") else {}
    return init_chat_model(spec, **kwargs)


def get_llm(config: RunnableConfig | None = None):
    """The model for this run: an injected one (tests, UI toggle) wins over SHIELD_LLM; None means rules only."""
    configurable = (config or {}).get("configurable", {})
    if "llm" in configurable:
        return configurable["llm"]
    return _from_env()


def ask_json(llm, system: str, user: str, config: RunnableConfig | None = None) -> tuple[dict | None, str]:
    """One LLM call that must return a JSON object. Returns (object, "") or (None, why it failed)."""
    try:
        msg = llm.invoke([("system", system), ("human", user)], config=config)
    except Exception as e:                       # network, auth, rate limit, refusal: fall back to rules
        return None, f"LLM call failed ({type(e).__name__})"
    text = msg.text if isinstance(getattr(msg, "text", None), str) else str(getattr(msg, "content", msg))
    match = re.search(r"\{.*\}", text, re.S)
    if not match:
        return None, "LLM answer had no JSON object"
    try:
        out: Any = json.loads(match.group(0))
    except json.JSONDecodeError:
        return None, "LLM answer was not valid JSON"
    return (out, "") if isinstance(out, dict) else (None, "LLM answer was not a JSON object")
