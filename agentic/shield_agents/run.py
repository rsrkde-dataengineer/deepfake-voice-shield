"""Run the agent team on a call from the terminal.

    python -m shield_agents.run                      # all seven calls: one summary table
    python -m shield_agents.run voice_clone          # one call, agent by agent, with the handoff
    python -m shield_agents.run voice_clone --approve            # you approve the fraud transfer (human in the loop)
    python -m shield_agents.run voice_clone --off voice_forensics  # what happens without an agent (ablation)
    python -m shield_agents.run voice_clone --card                 # also print the handoff card

LLM: set SHIELD_LLM (see .env.example); without it every agent runs on rules. LangSmith: set LANGSMITH_TRACING=true and
LANGSMITH_API_KEY, and every run (agents, tools, LLM calls) appears in your LangSmith project.
"""
from __future__ import annotations

import argparse
import os
import uuid

from dotenv import load_dotenv
from rich.console import Console
from rich.markdown import Markdown
from rich.panel import Panel
from rich.table import Table

from . import AGENTIC
from .registry import AGENTS

load_dotenv(AGENTIC / ".env")

from vshield import session  # noqa: E402  (after .env so VSHIELD_DATA can be set there)

from . import llm  # noqa: E402
from .graph import RUN_CONFIG, build, graph  # noqa: E402

con = Console()
STYLE = {"Gatekeeper": "cyan", "Voice Forensics": "magenta", "Conversation Analyst": "blue", "Verifier": "yellow",
         "Concierge": "green", "Risk Arbiter": "bold red", "Call Guardian": "bold white", "Scribe": "green",
         "Care agent": "bold green", "Shield": "dim", "Caller": "white", "Agent": "dim"}
ACTION_STYLE = {"PROCEED": "green", "STEP_UP": "yellow", "ESCALATE": "bold red", "AUTHORIZED_AGENT": "cyan"}


def tracing() -> str:
    on = os.getenv("LANGSMITH_TRACING", "").lower() in {"1", "true"} and os.getenv("LANGSMITH_API_KEY")
    return f"on, project '{os.getenv('LANGSMITH_PROJECT', 'default')}'" if on else "off"


def run_config(call_id: str, hitl: bool) -> dict:
    return {**RUN_CONFIG, "run_name": f"Call Guardian: {call_id}", "tags": ["shield", call_id],
            "metadata": {"call_id": call_id, "llm": llm.describe()},
            "configurable": {"thread_id": f"{call_id}-{uuid.uuid4().hex[:8]}", "hitl": hitl}}


def run(call_id: str, off: list[str], approve: bool) -> dict:
    from langgraph.checkpoint.memory import InMemorySaver
    from langgraph.types import Command
    g = build(InMemorySaver()) if approve else graph
    cfg = run_config(call_id, approve)
    res = g.invoke({"call_id": call_id, "disabled": off}, cfg)
    while "__interrupt__" in res:                       # the graph paused for a person
        ask = res["__interrupt__"][0].value
        con.print(Panel(f"[bold]{ask['question']}[/]\nRisk {ask['risk']:.0f}% · {ask['verdict']}\n"
                        + "\n".join(f"- {r}" for r in ask["reasons"]), title="Your approval", border_style="red"))
        answer = con.input("[bold]approve / override > [/]")
        res = g.invoke(Command(resume=answer), cfg)
    return res


def show_call(st: dict, card: bool):
    call, final = st["call"], st["history"][-1]
    con.rule(f"[bold]{call['title']}")
    con.print(f"[dim]{call['summary']}[/]\n[dim]LLM: {llm.describe()} · LangSmith tracing: {tracing()}[/]\n")
    last_turn = None
    for t in st["trace"]:
        if t["turn"] != last_turn and t["kind"] == "transcript":
            last_turn = t["turn"]
        who, kind = t["agent"], t["kind"]
        if kind == "transcript":
            ev = f"  [italic dim]({t['event'].replace('_', ' ')} on the customer's phone)[/]" if t.get("event") else ""
            con.print(f"\n[{STYLE.get(who, 'white')}]{who:>8}[/]  [italic]{t['text']}[/]{ev}")
            continue
        tag = {"alert": "[red]![/]", "action": "[green]>[/]", "llm": "[cyan]*[/]", "off": "[dim]-[/]"}.get(kind, " ")
        con.print(f"{'':>8}  {tag} [{STYLE.get(who, 'white')}]{who}[/]: {t['text']}")
    style = ACTION_STYLE.get(final["action"], "white")
    body = (f"[{style}]{final['action']}[/]  ·  fraud risk [bold]{final['risk']:.0f}%[/]  ·  {final['verdict']}\n\n"
            + "\n".join(f"- {r}" for r in final["reasons"]))
    h = st.get("handoff") or {}
    if h.get("summary"):
        body += f"\n\n[bold]Handoff summary ({h.get('summary_source')}):[/] {h['summary']}"
    if h.get("trust_token"):
        tok = h["trust_token"]
        body += f"\n[bold]Trust token:[/] {'VERIFIED, no re-verification on transfer' if tok['verified'] else 'not verified'}"
    if (st.get("review") or {}).get("decision"):
        body += f"\n[bold]Human review:[/] {st['review']['decision']}"
    con.print(Panel(body, title="Shield decision", border_style=style))
    if card and h.get("card"):
        con.print(Panel(Markdown(h["card"]), title="Transfer handoff card"))


def show_all(off: list[str]):
    t = Table(title=f"Shield agent team on the 7 verified calls · LLM: {llm.describe()} · LangSmith: {tracing()}"
              + (f" · OFF: {', '.join(off)}" if off else ""))
    for col in ("Call", "Truth", "Risk path (%)", "Final", "Verdict", "As expected"):
        t.add_column(col)
    for c in session.list_calls():
        call = session.load_call(c)
        st = run(c, off, approve=False)
        path, last = [], None
        for h in st["history"]:
            r = round(h["risk"])
            if r != last:
                path.append(str(r))
                last = r
        f = st["history"][-1]
        ok = f["action"] == call["expected_action"]
        t.add_row(c, call["ground_truth"].replace("_", " "), " > ".join(path),
                  f"[{ACTION_STYLE.get(f['action'], 'white')}]{f['action']}[/]", f["verdict"],
                  "[green]yes[/]" if ok else "[red]NO[/]")
    con.print(t)
    con.print("[dim]One call in detail: python -m shield_agents.run voice_clone   ·   "
              "what each agent is worth: python -m shield_agents.ablation[/]")


def main(argv: list[str] | None = None):
    keys = [a["key"] for a in AGENTS]
    ap = argparse.ArgumentParser(description="Run Shield's agent team on a recorded call.")
    ap.add_argument("call", nargs="?", default="all", help=f"one of {', '.join(session.list_calls())}, or all")
    ap.add_argument("--approve", action="store_true", help="pause for your approval before a fraud transfer")
    ap.add_argument("--off", default="", help=f"comma-separated agents to switch off: {', '.join(keys)}")
    ap.add_argument("--card", action="store_true", help="print the transfer handoff card")
    args = ap.parse_args(argv)
    off = [o.strip() for o in args.off.split(",") if o.strip()]
    bad = [o for o in off if o not in keys]
    if bad:
        ap.error(f"unknown agent(s): {', '.join(bad)}")
    if args.call == "all":
        show_all(off)
    else:
        show_call(run(args.call, off, args.approve), args.card)


if __name__ == "__main__":
    main()
