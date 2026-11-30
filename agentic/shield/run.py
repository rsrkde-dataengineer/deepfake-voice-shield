"""Terminal runner.

    python -m shield.run                    # all seven demo calls, one table
    python -m shield.run voice_clone        # one call, step by step, with the handoff card
    python -m shield.run --live ACC-1003 path/to/sample.wav [option]   # live models on your own WAV (ML venv)
"""
from __future__ import annotations

import argparse
import json
import os

from rich.console import Console
from rich.markdown import Markdown
from rich.panel import Panel
from rich.table import Table

from vshield.session import list_calls

from . import llm, policy
from .graph import screen

con = Console()
COLOR = {"PROCEED": "green", "VERIFY": "yellow", "ESCALATE": "red", "CONSENT": "blue", "STANDARD": "white"}
KIND = {"ok": "green", "alert": "red", "route": "cyan", "llm": "magenta", "info": "white"}


def header() -> None:
    tracing = os.getenv("LANGSMITH_TRACING", "").lower() == "true" and os.getenv("LANGSMITH_API_KEY")
    con.print(f"[dim]LLM: {llm.describe()} · LangSmith tracing: "
              f"{'on, project ' + os.getenv('LANGSMITH_PROJECT', 'default') if tracing else 'off'} · "
              f"similarity for AI voices: {'always' if policy.ALWAYS_SIMILARITY else 'skipped'}[/dim]")


def show(state: dict) -> None:
    con.rule(f"[bold]{state['ivr']['title']}")
    for t in state["trace"]:
        con.print(f"  [{KIND.get(t['kind'], 'white')}]{t['agent']:22s}[/] {t['text']}")
    d, rec = state["decision"], state["recommendation"]
    con.print(Panel(Markdown(rec["card"]), border_style=COLOR[d["action"]],
                    subtitle=f"story: {rec['story_source']} · trust token {rec['trust_token']['token_id']}"))


def table() -> None:
    t = Table(title="Shield phase 1: IVR screening of the seven demo calls", show_lines=False)
    for col in ("Call", "IVR option", "Spoof", "Voiceprint", "Agents that ran", "Action", "Outcome"):
        t.add_column(col)
    for cid in list_calls():
        s = screen(cid, tags=["batch"])
        d, sim = s["decision"], s.get("similarity") or {}
        ran = [a for a in ("Synthetic", "Similarity") if any(x["agent"].startswith(a) for x in s["trace"])]
        t.add_row(cid, f"{s['ivr']['option']} {s['ivr']['option_name'][:22]}",
                  f"{s['synthetic']['spoof_probability']:.0%}" if s.get("synthetic") else "-",
                  f"{sim['voice_similarity']:.2f}" if sim.get("voice_similarity") is not None else "skipped",
                  " + ".join(ran) + " + Recommendation", f"[{COLOR[d['action']]}]{d['action']}[/]", d["label"])
    con.print(t)
    con.print("[dim]One call in detail: python -m shield.run voice_clone[/dim]")


def main() -> None:
    ap = argparse.ArgumentParser(description="Shield phase 1: IVR screening with three agents")
    ap.add_argument("call", nargs="?", help="a demo call id (default: all), or with --live: ACCOUNT WAV [OPTION]")
    ap.add_argument("rest", nargs="*")
    ap.add_argument("--live", action="store_true", help="run the real models on a WAV file (needs the ML venv)")
    ap.add_argument("--json", action="store_true", help="print the raw decision as JSON")
    a = ap.parse_args()
    header()
    if a.live:
        req = {"account_id": a.call, "audio_path": os.path.abspath(a.rest[0]),
               "option": int(a.rest[1]) if len(a.rest) > 1 else 7}
        state = screen(request=req)
    elif a.call:
        state = screen(a.call)
    else:
        return table()
    if a.json:
        con.print_json(json.dumps({k: state[k] for k in ("ivr", "synthetic", "similarity", "decision",
                                                          "recommendation") if k in state}, default=str))
    else:
        show(state)


if __name__ == "__main__":
    main()
