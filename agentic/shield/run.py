"""Terminal runner.

    python -m shield.run                    # all seven demo calls on the three paths, one table
    python -m shield.run voice_clone        # one call, voice IVR, step by step, with the handoff card
    python -m shield.run voice_clone --short    # voice IVR, the caller says only 3 s: checked again with the agent
    python -m shield.run voice_clone --keypad   # keypad IVR: checked in the first 15 s with the agent
    python -m shield.run --live ACC-1003 ivr.wav [agent.wav] [--keypad]   # live models on your own WAVs (ML venv)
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

from . import ivr, llm, policy
from .graph import screen

con = Console()
COLOR = {"PROCEED": "green", "VERIFY": "yellow", "ESCALATE": "red", "CONSENT": "blue", "STANDARD": "white",
         "CHECKING": "cyan"}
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


PATHS = [("A · Voice IVR, full answer", {}), ("C · Voice IVR, 3 s answer", {"ivr_seconds": ivr.SHORT_ANSWER_SECONDS}),
         ("B · Keypad IVR", {"ivr_type": "keypad"})]


def table() -> None:
    t = Table(title="Shield phase 1: where Shield decides, for the seven demo calls on each IVR path", show_lines=False)
    for col in ("Call", "Spoof", "Voiceprint", *(name for name, _ in PATHS), "Outcome"):
        t.add_column(col)
    for cid in list_calls():
        runs = [screen(cid, llm=None, tags=["batch"], **kw) for _, kw in PATHS]
        first = runs[0]["checks"][0]
        cells = [f"[{COLOR[r['decision']['action']]}]{r['decision']['action']}[/] {policy.WHERE[r['decision']['where']]}"
                 for r in runs]
        t.add_row(cid, f"{first['spoof']:.0%}",
                  f"{first['similarity']:.2f}" if first["similarity"] is not None else "skipped", *cells,
                  runs[0]["decision"]["label"])
    con.print(t)
    con.print("[dim]Same answer on every path; only the place changes. Spoof and voiceprint: the 15 s IVR answer. "
              "One call in detail: python -m shield.run voice_clone [--short | --keypad][/dim]")


def main() -> None:
    ap = argparse.ArgumentParser(description="Shield phase 1: IVR and agent-call screening with three agents")
    ap.add_argument("call", nargs="?", help="a demo call id (default: all), or with --live: ACCOUNT IVR_WAV [AGENT_WAV]")
    ap.add_argument("rest", nargs="*")
    ap.add_argument("--keypad", action="store_true", help="keypad IVR: no voice in the IVR, check with the agent")
    ap.add_argument("--short", action="store_true", help="voice IVR, the caller says only 3 s")
    ap.add_argument("--option", type=int, default=7, help="--live: the IVR option (default 7)")
    ap.add_argument("--live", action="store_true", help="run the real models on WAV files (needs the ML venv)")
    ap.add_argument("--json", action="store_true", help="print the raw decision as JSON")
    a = ap.parse_args()
    header()
    kind = "keypad" if a.keypad else "voice"
    if a.live:
        wavs = [os.path.abspath(w) for w in a.rest]
        req = {"account_id": a.call, "option": a.option, "ivr_type": kind}
        if kind == "voice":
            req["audio_path"], wavs = wavs[0], wavs[1:]
        if wavs:
            req["agent_audio_path"] = wavs[0]
        state = screen(request=req)
    elif a.call:
        state = screen(a.call, ivr_type=kind, ivr_seconds=ivr.SHORT_ANSWER_SECONDS if a.short else None)
    else:
        return table()
    if a.json:
        con.print_json(json.dumps({k: state[k] for k in ("ivr", "checks", "decision", "recommendation")
                                   if k in state}, default=str))
    else:
        show(state)


if __name__ == "__main__":
    main()
