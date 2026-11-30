"""Build agentic/docs/Shield_agents.xlsx from the code, so the workbook cannot drift from what runs.

    cd agentic && .venv/bin/python -m shield_agents.ablation      # refresh reports/ablation.json first
    .venv/bin/python docs/build/excel_gen.py

Sources: shield_agents.registry (the agent catalogue), shield_agents.business (sizing and payback),
shield_agents.graph.run_call (the seven calls, rules only), reports/ablation.json, DESIGN.md section 5.
"""
from __future__ import annotations

import json
import re
import sys
import time
from pathlib import Path

AGENTIC = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(AGENTIC))

from openpyxl import Workbook                                            # noqa: E402
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side   # noqa: E402
from openpyxl.utils import get_column_letter                             # noqa: E402

from shield_agents import business, registry                           # noqa: E402
from shield_agents.graph import run_call                               # noqa: E402
from vshield import impact, session                                    # noqa: E402

OUT = AGENTIC / "docs" / "Shield_agents.xlsx"
ABLATION = json.loads((AGENTIC / "reports" / "ablation.json").read_text())

# ---- style ------------------------------------------------------------------------------------------------------
INK, RED, WHITE = "141414", "E0161E", "FFFFFF"
FONT = "Arial"
FILL = {k: PatternFill("solid", fgColor=v) for k, v in {
    "head": INK, "input": "E8F0FE", "calc": "F4F4F2", "check": "FFF8E1", "note": "FAFAF8",
    "correct": "DDF2E3", "changed": "EEF7F0", "degraded": "FFE9B3", "wrong": "F9C9CB",
    "rules": "E3E7EE", "ml": "D8EEF0", "llm": "EDE3F6", "offline": "E2F0D9", "human": "FCE4E4", "section": "EAEAE6",
}.items()}
THIN = Side(style="thin", color="D0D0CC")
BOX = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)
WRAP = Alignment(wrap_text=True, vertical="top")
CENTER = Alignment(wrap_text=True, vertical="top", horizontal="center")

CALL_LABEL = {
    "genuine_customer": "Genuine customer", "genuine_new_number": "Genuine, new number abroad",
    "voice_clone": "Voice clone", "human_impersonator": "Human impersonator", "ai_negotiator": "AI negotiator",
    "human_negotiator": "Human bill negotiator", "ai_assistant": "Customer's AI assistant",
}
AGENT_NAME = {a["key"]: a["name"] for a in registry.all_agents()}


def font(**kw) -> Font:
    return Font(name=FONT, size=kw.pop("size", 10), **kw)


def title(ws, text: str, how: str, width_cols: int) -> int:
    """Title, red rule and a 'How to read this sheet' line. Returns the next free row."""
    ws["A1"] = text
    ws["A1"].font = font(size=16, bold=True, color=INK)
    ws.row_dimensions[1].height = 26
    for c in range(1, width_cols + 1):
        ws.cell(row=2, column=c).border = Border(top=Side(style="medium", color=RED))
    ws["A3"] = "How to read this sheet: " + how
    ws["A3"].font = font(italic=True, color="555555")
    ws["A3"].alignment = Alignment(wrap_text=True, vertical="top")
    ws.merge_cells(start_row=3, start_column=1, end_row=3, end_column=width_cols)
    ws.row_dimensions[3].height = 30
    return 5


def header(ws, row: int, labels: list[str], col: int = 1) -> None:
    for i, lab in enumerate(labels):
        c = ws.cell(row=row, column=col + i, value=lab)
        c.font = font(bold=True, color=WHITE)
        c.fill = FILL["head"]
        c.alignment = Alignment(wrap_text=True, vertical="center")
        c.border = BOX
    ws.row_dimensions[row].height = 30


def put(ws, row: int, col: int, value, fill: str | None = None, bold=False, fmt: str | None = None,
        align=WRAP, color: str | None = None):
    c = ws.cell(row=row, column=col, value=value)
    c.font = font(bold=bold, color=color)
    c.alignment = align
    c.border = BOX
    if fill:
        c.fill = FILL[fill]
    if fmt:
        c.number_format = fmt
    return c


def section(ws, row: int, text: str, width_cols: int) -> int:
    c = ws.cell(row=row, column=1, value=text)
    c.font = font(size=12, bold=True, color=INK)
    for col in range(1, width_cols + 1):
        ws.cell(row=row, column=col).fill = FILL["section"]
    ws.row_dimensions[row].height = 20
    return row + 1


def widths(ws, ws_widths: list[int]) -> None:
    for i, w in enumerate(ws_widths, start=1):
        ws.column_dimensions[get_column_letter(i)].width = w


def landscape(ws) -> None:
    ws.page_setup.orientation = "landscape"
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 0
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.print_options.gridLines = False
    ws.sheet_view.showGridLines = False


def row_height(ws, row: int, texts: list[str], col_widths: list[float], minimum: float = 15) -> None:
    """Rough row height so wrapped text is visible (Excel does not auto-fit wrapped rows written by openpyxl)."""
    lines = 1
    for text, w in zip(texts, col_widths):
        if text is None:
            continue
        chars = max(8, int(w * 1.2))
        n = sum(max(1, -(-len(part) // chars)) for part in str(text).split("\n"))
        lines = max(lines, n)
    ws.row_dimensions[row].height = max(minimum, 13 * lines + 4)


# ---- data from the code -----------------------------------------------------------------------------------------
def replay_all() -> tuple[dict, float]:
    t0 = time.perf_counter()
    states = {c: run_call(c, llm=None) for c in session.list_calls()}
    return states, time.perf_counter() - t0


def ablation_by(agent: str, call: str) -> dict:
    return next(r for r in ABLATION["rows"] if r["agent"] == agent and r["call"] == call)


def evidence_text(agent: dict) -> str:
    key = agent["key"]
    if key == "risk_arbiter":
        return ("Not switched off in the ablation: it is the decision itself. Deliberately rules, so the same evidence "
                "always gives the same risk, verdict and action (pytest asserts the 7 outcomes).")
    if key in ABLATION["summary"]:
        s = ABLATION["summary"][key]
        lines = [f"Switched off: {s['wrong']} wrong and {s['degraded']} degraded outcomes on the 7 calls."]
        for e in s["effects"]:
            call, _, what = e.partition(": ")
            if key == "scribe":
                lines.append("All 7 calls: " + what)
                break
            lines.append(f"- {CALL_LABEL.get(call, call)}: {what}")
        return "\n".join(lines)
    return "Not measurable on 7 replayed calls (it works across many calls over weeks). Rationale: " + agent["why_agent"]


def llm_flag(agent: dict) -> tuple[str, str]:
    """(text, fill) for the 'Uses an LLM?' column."""
    llm = agent["llm"].lower()
    if llm.startswith("none"):
        return "No", "rules"
    if "advisory" in llm or "cue" in llm:
        return "Optional, advisory only", "llm"
    return "Optional, validated, rules fallback", "llm"


def kind_fill(agent: dict) -> str:
    k = agent["kind"].lower()
    if agent["group"] == "Learning loop":
        return "offline"
    if "ml tool" in k:
        return "ml"
    if "llm" in k and "not an llm" not in k:
        return "llm"
    return "rules"


# ---- sheet 1: Agents ----------------------------------------------------------------------------------------------
def sheet_agents(wb: Workbook) -> None:
    ws = wb.active
    ws.title = "Agents"
    cols = ["#", "Agent", "When", "Kind", "Uses an LLM?", "Goal", "Responsibilities", "LangChain tools",
            "May do alone", "Needs a person", "LLM role", "Why it must be an agent (justification)",
            "Evidence: what breaks without it", "Fallback if down", "Latency target", "Existing code", "KPI",
            "Risk & mitigation"]
    w = [4, 18, 20, 24, 16, 30, 46, 20, 22, 22, 26, 44, 52, 26, 20, 26, 26, 30]
    widths(ws, w)
    r = title(ws, "Deepfake Voice Shield: the agent team",
              "one row per agent (8 act during the call, 4 learn after it). 'Kind' and 'Uses an LLM?' show which "
              "agents are rules or measured models. 'Evidence' comes from switching each agent off and replaying the "
              "seven verified calls (sheet Ablation).", len(cols))
    ws.cell(row=r, column=2, value="Principle").font = font(bold=True)
    c = ws.cell(row=r, column=3, value=registry.PRINCIPLE)
    c.font = font(bold=True, color=RED, size=11)
    ws.merge_cells(start_row=r, start_column=3, end_row=r, end_column=9)
    r += 1
    ws.cell(row=r, column=2, value="Legend").font = font(bold=True)
    for i, (k, lab) in enumerate([("rules", "Rules / deterministic"), ("ml", "Measured ML models, no LLM"),
                                  ("llm", "LLM optional (validated, rules fallback)"),
                                  ("offline", "Learning loop (offline)"), ("human", "A person approves")]):
        put(ws, r, 3 + i, lab, fill=k)
    ws.row_dimensions[r].height = 28
    r += 2
    head_row = r
    header(ws, r, cols)
    for n, a in enumerate(registry.all_agents(), start=1):
        r += 1
        flag, flag_fill = llm_flag(a)
        vals = [n, a["name"], a["when"], a["kind"], flag, a["goal"], "\n".join("- " + x for x in a["responsibilities"]),
                "\n".join(a["tools"]), a["alone"], a["human"], a["llm"], a["why_agent"], evidence_text(a),
                a["fallback"], a["latency"], a["code"], a["kpi"], a["risk"]]
        for ci, v in enumerate(vals, start=1):
            put(ws, r, ci, v)
        ws.cell(row=r, column=2).font = font(bold=True)
        ws.cell(row=r, column=4).fill = FILL[kind_fill(a)]
        ws.cell(row=r, column=5).fill = FILL[flag_fill]
        if a["human"] and not a["human"].lower().startswith("none"):
            ws.cell(row=r, column=10).fill = FILL["human"]
        if a["key"] == "risk_arbiter":
            ws.cell(row=r, column=4).font = font(bold=True, color=RED)
        row_height(ws, r, [str(v) for v in vals], w)
    ws.freeze_panes = ws.cell(row=head_row + 1, column=3)
    ws.auto_filter.ref = f"A{head_row}:{get_column_letter(len(cols))}{r}"
    landscape(ws)


# ---- sheet 2: Ablation ------------------------------------------------------------------------------------------
def sheet_ablation(wb: Workbook) -> None:
    ws = wb.create_sheet("Ablation")
    calls = session.list_calls()
    cols = ["Agent switched off"] + [f"{CALL_LABEL[c]}\n(expected {session.load_call(c)['expected_action']})"
                                     for c in calls] + ["Wrong", "Degraded"]
    w = [24] + [30] * len(calls) + [10, 10]
    widths(ws, w)
    r = title(ws, "Ablation: switch one agent off, replay the seven verified calls",
              "each row turns one agent off; each cell is the outcome of that call without it. Green = correct, "
              "amber = degraded (right action but a real cost), red = wrong. A pale green cell with text is still "
              "correct but labelled or escalated differently.", len(cols))
    header(ws, r, cols)
    head_row = r
    r += 1
    put(ws, r, 1, "Full team (nothing off)", bold=True)
    for ci, c in enumerate(calls, start=2):
        f = ABLATION["full_team"][c]
        put(ws, r, ci, f"correct\n{f['action']} at {f['risk']}%: {f['verdict']}", fill="correct")
    put(ws, r, len(calls) + 2, 0, align=CENTER)
    put(ws, r, len(calls) + 3, 0, align=CENTER)
    row_height(ws, r, [None] + ["x" * 70] * len(calls), w)
    for agent in ABLATION["summary"]:
        r += 1
        put(ws, r, 1, AGENT_NAME[agent], bold=True)
        texts = []
        for ci, c in enumerate(calls, start=2):
            row = ablation_by(agent, c)
            g, eff = row["grade"], row["effect"]
            text = g.upper() if g != "correct" else "correct"
            if eff:
                text += "\n" + eff
            fill = g if g != "correct" else ("changed" if eff else "correct")
            put(ws, r, ci, text, fill=fill, bold=g == "wrong")
            texts.append(text)
        s = ABLATION["summary"][agent]
        put(ws, r, len(calls) + 2, s["wrong"], fill="wrong" if s["wrong"] else None, align=CENTER, bold=True)
        put(ws, r, len(calls) + 3, s["degraded"], fill="degraded" if s["degraded"] else None, align=CENTER, bold=True)
        row_height(ws, r, [None] + texts, w)
    r += 1
    put(ws, r, 1, "Risk Arbiter", bold=True)
    put(ws, r, 2, "Not switched off: it is the decision itself (rules, deliberately not an LLM).", fill="note")
    ws.merge_cells(start_row=r, start_column=2, end_row=r, end_column=len(calls) + 3)
    ws.freeze_panes = ws.cell(row=head_row + 1, column=2)
    r += 2
    r = section(ws, r, "Method", len(cols))
    notes = [
        "Each run replays the seven recorded calls through the LangGraph agent team with one agent switched off "
        "(its signals are left out of the Risk Arbiter's fusion and it takes no actions).",
        "Counterfactual rule: a check (liveness phrase, account question, owner confirmation) counts only if Shield "
        "itself had asked for that kind of check before it happened. The calls were recorded with the full team.",
        "No answers are invented: a check Shield would not have asked is dropped, not simulated.",
        "Rules only (no LLM), so the result is reproducible: cd agentic && .venv/bin/python -m shield_agents.ablation",
        "Grades: genuine customer = correct only if verified (and, for a SIM change, after a liveness check); fraud = "
        "correct if escalated, degraded if only held, wrong if it proceeds; AI assistant = correct if served after "
        "the customer's consent.",
        "Limits: seven scripted calls show the mechanism, not statistics. The shadow pilot measures it on real "
        f"traffic. Generated {ABLATION['generated']}.",
    ]
    for n in notes:
        put(ws, r, 1, "- " + n, fill="note")
        ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=len(cols))
        ws.row_dimensions[r].height = 28
        r += 1
    landscape(ws)


# ---- sheet 3: Use-case coverage ---------------------------------------------------------------------------------
HOW = {
    "genuine_customer": "Human voice that matches the voiceprint (Voice Forensics): verified. The Scribe's trust token "
                        "spares the next agent the re-verification.",
    "genuine_new_number": "Gatekeeper flags a SIM change from an unknown hotel line abroad; the Supervisor asks the "
                          "liveness phrase; the Verifier passes it; the voiceprint matches: verified.",
    "voice_clone": "Voiceprint MATCHES, but Voice Forensics hears synthetic speech (clone pattern); the clone fails "
                   "the liveness phrase (2.1x slower than its own baseline): escalated.",
    "human_impersonator": "A live human voice, not the holder's (voiceprint about 0): the Supervisor asks an "
                          "account-history question, which fails; the owner taps 'Not me': escalated.",
    "ai_negotiator": "Synthetic voice plus a bot negotiation script from the first caller turn (bot pattern); the "
                     "liveness phrase also fails.",
    "human_negotiator": "The number touched 37 accounts this week (Gatekeeper); human voice, not the holder's; cannot "
                        "answer the account-history question: escalated as a bill negotiator.",
    "ai_assistant": "The caller says it is an AI assistant (Conversation Analyst); the Concierge sends a consent "
                    "request; the customer approves: served within a limited scope.",
}


def risk_path(history: list[dict]) -> str:
    vals = [round(h["risk"]) for h in history]
    out = [vals[0]]
    for v in vals[1:]:
        if v != out[-1]:
            out.append(v)
    return f"{out[0]} (pre-answer) → " + " → ".join(str(v) for v in out[1:]) if len(out) > 1 else f"{out[0]}"


def sheet_coverage(wb: Workbook, states: dict, secs: float) -> None:
    ws = wb.create_sheet("Use-case coverage")
    cols = ["#", "Use case", "Caller (fictional account)", "Request (IVR intent)", "Truth", "Risk path, %",
            "Final action", "Final verdict", "Synthetic voice (last turn)", "Voiceprint similarity (last turn)",
            "Checks done", "Decisive agents (switching one off breaks it)",
            "Also contributes (switching one off changes the label or timing)", "How the team decided"]
    w = [4, 20, 24, 16, 16, 26, 16, 28, 14, 14, 36, 28, 30, 50]
    widths(ws, w)
    r = title(ws, "Use-case coverage: the seven verified calls through the agent team",
              "each row is one recorded call replayed by the agents (rules only, stored model scores). 'Decisive' "
              "and 'Also contributes' are computed from the ablation, so they show which agents each case depends "
              "on.", len(cols))
    header(ws, r, cols)
    head_row = r
    accounts = session.load_accounts()
    for n, (c, st) in enumerate(states.items(), start=1):
        r += 1
        call = st["call"]
        acct = accounts[call["account_id"]]
        f = st["history"][-1]
        sv, vp = st["signals"].get("synthetic_voice") or {}, st["signals"].get("voiceprint") or {}
        checks = [x["verdict"] for x in (st["checks"].get("liveness", []) + st["checks"].get("identity", []))]
        if (st.get("consent") or {}).get("approved"):
            checks.append("Customer approved the AI assistant on their phone")
        decisive = [AGENT_NAME[a] for a in ABLATION["summary"]
                    if a != "scribe" and ablation_by(a, c)["grade"] != "correct"]
        contrib = [AGENT_NAME[a] for a in ABLATION["summary"]
                   if a != "scribe" and ablation_by(a, c)["grade"] == "correct" and ablation_by(a, c)["effect"]]
        if not decisive:
            decisive_text = "None alone: layered defence (removing any one agent still gives the right outcome)"
        else:
            decisive_text = ", ".join(decisive)
        vals = [n, CALL_LABEL[c], f"{acct['name']} ({call['account_id']})",
                call["telecom"]["ivr_intent"].replace("_", " "), call["ground_truth"].replace("_", " "),
                risk_path(st["history"]), f["action"], f["verdict"],
                sv.get("score") if sv.get("available") else None,
                (vp.get("details") or {}).get("similarity") if vp.get("available") else None,
                "\n".join("- " + x for x in checks) or "None needed", decisive_text,
                ", ".join(contrib) or "-", HOW[c]]
        for ci, v in enumerate(vals, start=1):
            cell = put(ws, r, ci, v)
            if ci == 9:
                cell.number_format = "0%"
            if ci == 10:
                cell.number_format = "0.00"
        ws.cell(row=r, column=2).font = font(bold=True)
        act_fill = {"PROCEED": "correct", "ESCALATE": "wrong", "AUTHORIZED_AGENT": "llm"}.get(f["action"], "degraded")
        ws.cell(row=r, column=7).fill = FILL[act_fill]
        row_height(ws, r, [str(v) for v in vals], w)
    ws.freeze_panes = ws.cell(row=head_row + 1, column=3)
    ws.auto_filter.ref = f"A{head_row}:{get_column_letter(len(cols))}{r}"
    r += 2
    notes = [
        "Synthetic voice = Spectra-AASIST probability (0.5 = the model card's line). Voiceprint = NVIDIA TitaNet-Large "
        "cosine similarity to the voiceprint on file (match >= 0.70, 'not the holder' <= 0.55).",
        "Model scores were computed on real audio (LibriSpeech humans, a Chatterbox clone, Kokoro TTS) and stored per "
        "turn; transcripts, call timing, caller IDs and accounts are scripted and fictional (555 numbers).",
        f"The agent team reproduces the engine's risk, verdict, action and suggested check on every turn of all seven "
        f"calls (tests/test_agents.py). Replaying all seven calls took {secs:.2f} s on a laptop (stored scores, rules "
        "only): the orchestration adds negligible latency.",
    ]
    for t in notes:
        put(ws, r, 1, "- " + t, fill="note")
        ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=len(cols))
        ws.row_dimensions[r].height = 28
        r += 1
    landscape(ws)


# ---- sheet 4: Guardrails & autonomy -----------------------------------------------------------------------------
def design_guardrails() -> list[tuple[str, str]]:
    text = (AGENTIC / "DESIGN.md").read_text()
    block = text.split("## 5. Guardrails", 1)[1].split("**Autonomy ladder:**", 1)[0]
    rows = []
    for line in block.splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) == 2 and cells[0] not in ("Risk", "---") and not set(cells[0]) <= {"-"}:
            rows.append((cells[0], cells[1]))
    return rows


def enforced_in(guard: str) -> str:
    g = guard.lower()
    if "arbiter alone" in g:
        return "agents/risk_arbiter.py + vshield/fusion.py"
    if "allowed list" in g:
        return "agents/supervisor.py (_validate)"
    if "quote" in g:
        return "agents/conversation_analyst.py (llm_cues)"
    if "scribe" in g:
        return "agents/scribe.py (_llm_summary)"
    if "rules fallback" in g:
        return "llm.py (ask_json) + every LLM step"
    if "fail-safe" in g:
        return "Deployment design (DESIGN.md §7, Resilience)"
    if "calibrator" in g:
        return "fusion.py actions + learning loop (Calibrator)"
    return "Platform controls (DESIGN.md §7)"


def sheet_guardrails(wb: Workbook) -> None:
    ws = wb.create_sheet("Guardrails & autonomy")
    w = [34, 60, 40]
    widths(ws, w)
    r = title(ws, "Guardrails and autonomy",
              "what can go wrong with an agentic system and the control for each; how much Shield may do on its own "
              "at each stage; the actions it may recommend and who approves them; what it never does.", 3)
    r = section(ws, r, "LLM and platform guardrails (DESIGN.md §5)", 3)
    header(ws, r, ["Risk", "Guardrail", "Enforced in"])
    for risk, guard in design_guardrails():
        r += 1
        put(ws, r, 1, risk, bold=True)
        put(ws, r, 2, guard)
        put(ws, r, 3, enforced_in(guard), fill="calc")
        row_height(ws, r, [risk, guard, enforced_in(guard)], w)
    r += 2
    r = section(ws, r, "Autonomy ladder", 3)
    header(ws, r, ["Level", "What Shield does", "When"])
    for lvl, name, does, when in registry.AUTONOMY:
        r += 1
        put(ws, r, 1, f"{lvl}  {name}", bold=True, fill="human" if lvl == "-" else None)
        put(ws, r, 2, does)
        put(ws, r, 3, when)
        row_height(ws, r, [name, does, when], w)
    r += 2
    r = section(ws, r, "Next best actions the Supervisor may recommend", 3)
    header(ws, r, ["Action (code key)", "What it means", "Who approves"])
    for key, (label, approval) in registry.NEXT_ACTIONS.items():
        r += 1
        put(ws, r, 1, key)
        put(ws, r, 2, label)
        put(ws, r, 3, approval, fill="human" if "approves" in approval.lower() or "asks" in approval.lower() else
            "calc")
    r += 2
    r = section(ws, r, "Never, at any autonomy level", 3)
    for item in registry.NEVER:
        r += 1
        put(ws, r, 1, item, bold=True, fill="wrong")
    r += 2
    put(ws, r, 1, "Only actions on the Risk Arbiter's allowed list for the current decision can be shown "
                  "(tools.allowed_actions). An LLM choice outside that list is replaced by the policy default.",
        fill="note")
    ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=3)
    ws.row_dimensions[r].height = 30
    landscape(ws)


# ---- sheet 5: Sizing & cost -------------------------------------------------------------------------------------
INPUT_INFO = {   # key: (label, unit, number format, source / assumption)
    "calls_per_day": ("Care calls reaching an agent per day", "calls", "#,##0",
                      "Assumption: replace with Looker (chip_cs) volumes. Pilot = one high-risk queue."),
    "busy_hour_share": ("Share of the day's calls in the busiest hour", "%", "0%", "Assumption (typical care curve)"),
    "handle_minutes": ("Average handle time", "minutes", "0.0", "Assumption: replace with Looker"),
    "asr_streams_per_gpu": ("Streaming-ASR sessions per NVIDIA L4", "streams", "#,##0",
                            "Conservative assumption for Riva Parakeet; load-test in the pilot"),
    "windows_per_call_minute": ("Voice windows scored per call per minute", "windows", "0", "4 s windows on caller speech"),
    "gpu_ms_per_window": ("GPU time per window, both voice models", "ms", "0",
                          "Assumption for TitaNet + Spectra-AASIST batched on L4; load-test"),
    "gpu_target_utilisation": ("Target GPU utilisation", "%", "0%", "Leaves room for latency"),
    "headroom": ("Headroom factor (failover, peaks)", "x", "0.00", "High availability"),
    "gpu_node_per_hour": ("GPU node price per hour (g2-standard-8, 1x L4)", "$/h", "$#,##0.00",
                          "Approx. on-demand list price; check the GCP pricing calculator (CUDs cut it ~1/3)"),
    "calls_per_cpu_node": ("Concurrent calls per CPU node (n2-standard-8)", "calls", "#,##0",
                           "Media gateway + agents; assumption"),
    "cpu_node_per_hour": ("CPU node price per hour (n2-standard-8)", "$/h", "$#,##0.00",
                          "Approx. on-demand list price; check the GCP pricing calculator"),
    "managed_services_per_month": ("Managed services per month", "$/month", "$#,##0",
                                   "Memorystore, AlloyDB, Pub/Sub, BigQuery, logging: assumption"),
    "llm_share_of_calls": ("Calls that need an LLM hint or summary", "%", "0%",
                           "Step-up, escalated and transferred calls; the LLM is optional"),
    "llm_calls_per_call": ("LLM calls per such call", "calls", "0", "Supervisor hint + Scribe summary"),
    "llm_tokens_in": ("Input tokens per LLM call", "tokens", "#,##0", "Assumption"),
    "llm_tokens_out": ("Output tokens per LLM call", "tokens", "#,##0", "Assumption"),
    "llm_price_in_per_m": ("LLM price per 1M input tokens", "$", "$#,##0.00",
                           "Placeholder: set to the approved model's price (or 0 with self-hosted NIM GPUs)"),
    "llm_price_out_per_m": ("LLM price per 1M output tokens", "$", "$#,##0.00", "Placeholder, as above"),
}


def sheet_sizing(wb: Workbook) -> None:
    ws = wb.create_sheet("Sizing & cost")
    w = [52, 16, 16, 16, 16, 60]
    widths(ws, w)
    r = title(ws, "Sizing, run cost and payback (live formulas)",
              "blue cells are editable assumptions; grey cells are Excel formulas that recompute; yellow 'Python "
              "check' cells are the values from agentic/shield_agents/business.py, so you can see the formulas agree. "
              "All prices are approximate list prices: check the GCP pricing calculator.", 6)
    full, pilot = business.run_cost(), business.run_cost(business.PILOT)

    # inputs
    r = section(ws, r, "A. Inputs", 6)
    header(ws, r, ["Input", "Full scale", "Pilot (one queue)", "Unit", "Source / assumption", ""])
    ws.merge_cells(start_row=r, start_column=5, end_row=r, end_column=6)
    ref: dict[str, tuple[str, str]] = {}
    for key, (label, unit, fmt, src) in INPUT_INFO.items():
        r += 1
        put(ws, r, 1, label)
        put(ws, r, 2, business.SIZING[key], fill="input", fmt=fmt, color="1F4ED8")
        put(ws, r, 3, business.PILOT[key], fill="input", fmt=fmt, color="1F4ED8")
        put(ws, r, 4, unit)
        put(ws, r, 5, src, fill="note")
        put(ws, r, 6, None, fill="note")
        ws.merge_cells(start_row=r, start_column=5, end_row=r, end_column=6)
        ref[key] = (f"$B${r}", f"$C${r}")
    r += 1
    put(ws, r, 1, "Hours per year")
    put(ws, r, 2, 8760, fill="calc", fmt="#,##0")
    put(ws, r, 3, 8760, fill="calc", fmt="#,##0")
    put(ws, r, 4, "hours")
    hours = (f"$B${r}", f"$C${r}")

    # outputs
    r += 2
    r = section(ws, r, "B. Run cost per year (formulas)", 6)
    header(ws, r, ["Output", "Full scale", "Pilot (one queue)", "Python check: full", "Python check: pilot", "Formula"])
    out_ref: dict[str, tuple[str, str]] = {}

    def output(name: str, label: str, formula, fmt: str, py_full, py_pilot, explain: str):
        nonlocal r
        r += 1
        put(ws, r, 1, label, bold=name == "total")
        for col, i in ((2, 0), (3, 1)):
            put(ws, r, col, "=" + formula(i), fill="calc", fmt=fmt, bold=name == "total")
        put(ws, r, 4, py_full, fill="check", fmt=fmt)
        put(ws, r, 5, py_pilot, fill="check", fmt=fmt)
        put(ws, r, 6, explain, fill="note")
        out_ref[name] = (f"$B${r}", f"$C${r}")

    def v(key, i):
        return ref[key][i]

    output("concurrent", "Peak concurrent calls",
           lambda i: f"{v('calls_per_day', i)}*{v('busy_hour_share', i)}*{v('handle_minutes', i)}/60", "#,##0",
           full["peak_concurrent_calls"], pilot["peak_concurrent_calls"], "calls/day x busy-hour share x AHT / 60")
    output("asr_gpus", "GPUs for streaming ASR (before headroom)",
           lambda i: f"{out_ref['concurrent'][i]}/{v('asr_streams_per_gpu', i)}", "0.00", None, None,
           "concurrent calls / streams per GPU")
    output("model_gpus", "GPUs for the voice models (before headroom)",
           lambda i: (f"{out_ref['concurrent'][i]}*{v('windows_per_call_minute', i)}/60*{v('gpu_ms_per_window', i)}"
                      f"/1000/{v('gpu_target_utilisation', i)}"), "0.00", None, None,
           "windows per second x GPU seconds per window / target utilisation")
    output("gpus", "NVIDIA L4 GPU nodes",
           lambda i: f"MAX(2,CEILING(({out_ref['asr_gpus'][i]}+{out_ref['model_gpus'][i]})*{v('headroom', i)},1))",
           "0", full["gpus"], pilot["gpus"], "at least 2 for availability")
    output("cpu_nodes", "CPU nodes",
           lambda i: f"MAX(2,CEILING({out_ref['concurrent'][i]}/{v('calls_per_cpu_node', i)}*{v('headroom', i)},1))",
           "0", full["cpu_nodes"], pilot["cpu_nodes"], "at least 2 for availability")
    output("gpu", "GPU cost per year",
           lambda i: f"{out_ref['gpus'][i]}*{v('gpu_node_per_hour', i)}*{hours[i]}", "$#,##0", full["gpu"], pilot["gpu"],
           "GPU nodes x price per hour x 8,760")
    output("cpu", "CPU cost per year",
           lambda i: f"{out_ref['cpu_nodes'][i]}*{v('cpu_node_per_hour', i)}*{hours[i]}", "$#,##0", full["cpu"],
           pilot["cpu"], "CPU nodes x price per hour x 8,760")
    output("managed", "Managed services per year",
           lambda i: f"{v('managed_services_per_month', i)}*12", "$#,##0", full["managed"], pilot["managed"],
           "per month x 12")
    output("llm", "LLM per year (optional)",
           lambda i: (f"{v('calls_per_day', i)}*365*{v('llm_share_of_calls', i)}*{v('llm_calls_per_call', i)}*"
                      f"({v('llm_tokens_in', i)}*{v('llm_price_in_per_m', i)}+{v('llm_tokens_out', i)}*"
                      f"{v('llm_price_out_per_m', i)})/1000000"), "$#,##0", full["llm"], pilot["llm"],
           "calls x share x LLM calls x token cost")
    output("total", "Total run cost per year",
           lambda i: "+".join(out_ref[k][i] for k in ("gpu", "cpu", "managed", "llm")), "$#,##0", full["total"],
           pilot["total"], "GPU + CPU + managed + LLM")
    run_full, run_pilot = out_ref["total"]

    # build
    r += 2
    r = section(ws, r, "C. Build cost (one time, internal hours at the sprint rate card)", 6)
    r += 1
    put(ws, r, 1, "Rate card: developer / IT, $ per hour")
    put(ws, r, 2, impact.RATE_CARD["developer"], fill="input", fmt="$#,##0", color="1F4ED8")
    rate_dev = f"$B${r}"
    r += 1
    put(ws, r, 1, "Rate card: business / SME, $ per hour")
    put(ws, r, 2, impact.RATE_CARD["business"], fill="input", fmt="$#,##0", color="1F4ED8")
    rate_biz = f"$B${r}"
    r += 1
    header(ws, r, ["Agentic work package (on top of the base build)", "Developer hours", "Business hours", "Cost", "",
                   ""])
    first = r + 1
    for name, dev, biz in business.AGENTIC_PACKAGES:
        r += 1
        put(ws, r, 1, name)
        put(ws, r, 2, dev, fill="input", fmt="#,##0", color="1F4ED8")
        put(ws, r, 3, biz, fill="input", fmt="#,##0", color="1F4ED8")
        put(ws, r, 4, f"=B{r}*{rate_dev}+C{r}*{rate_biz}", fill="calc", fmt="$#,##0")
    last = r
    r += 1
    put(ws, r, 1, "Agentic increment", bold=True)
    put(ws, r, 2, f"=SUM(B{first}:B{last})", fill="calc", fmt="#,##0", bold=True)
    put(ws, r, 3, f"=SUM(C{first}:C{last})", fill="calc", fmt="#,##0", bold=True)
    put(ws, r, 4, f"=SUM(D{first}:D{last})", fill="calc", fmt="$#,##0", bold=True)
    put(ws, r, 5, business.agentic_build()[2], fill="check", fmt="$#,##0")
    put(ws, r, 6, "Python check in column E", fill="note")
    agentic_cost = f"$D${r}"
    r += 1
    put(ws, r, 1, "Base build (submitted business case: 580 hours, Large)")
    put(ws, r, 4, business.BASE_BUILD, fill="input", fmt="$#,##0", color="1F4ED8")
    base_cost = f"$D${r}"
    r += 1
    put(ws, r, 1, "Total build", bold=True)
    put(ws, r, 4, f"={base_cost}+{agentic_cost}", fill="calc", fmt="$#,##0", bold=True)
    put(ws, r, 5, business.TOTAL_BUILD, fill="check", fmt="$#,##0")
    total_build = f"$D${r}"

    # value
    r += 2
    r = section(ws, r, "D. Value: transfers that skip re-verification (the brief)", 6)
    r += 1
    put(ws, r, 1, "Transferred calls per year")
    put(ws, r, 2, business.TRANSFERS_PER_YEAR, fill="input", fmt="#,##0", color="1F4ED8")
    transfers = f"$B${r}"
    r += 1
    put(ws, r, 1, "Seconds saved per verified transfer (brief: 60-90 s)")
    put(ws, r, 2, business.SECONDS_SAVED, fill="input", fmt="0", color="1F4ED8")
    secs = f"$B${r}"
    r += 1
    put(ws, r, 1, "Agent cost per hour (brief)")
    put(ws, r, 2, business.HOURLY_COST, fill="input", fmt="$#,##0", color="1F4ED8")
    hourly = f"$B${r}"
    r += 1
    put(ws, r, 1, "Submitted run-cost estimate (team, model hosting only)")
    put(ws, r, 2, business.SUBMITTED_RUN_COST, fill="input", fmt="$#,##0", color="1F4ED8")
    submitted = f"$B${r}"

    # stress table
    r += 2
    r = section(ws, r, "E. Payback in days under stress (formulas; Python check below)", 6)
    scen = [("Submitted estimate ($2k/yr)", submitted), ("Pilot scale", run_pilot), ("Full production scale", run_full),
            ("Full scale x2 (stress)", f"2*{run_full}")]
    header(ws, r, ["Share of transfers verified", "Savings per year"] + [s[0] for s in scen])
    stress = business.stress_table()
    for row in stress:
        r += 1
        put(ws, r, 1, row["share_verified"], fill="input", fmt="0%", color="1F4ED8")
        put(ws, r, 2, f"={transfers}*{secs}/3600*{hourly}*A{r}", fill="calc", fmt="$#,##0")
        for ci, (_, run_ref) in enumerate(scen, start=3):
            put(ws, r, ci, f'=IF(B{r}>{run_ref},{total_build}/((B{r}-({run_ref}))/365),"never")', fill="calc",
                fmt="0")
    r += 1
    header(ws, r, ["Python check", "Savings per year"] + [s[0] for s in scen])
    for row in stress:
        r += 1
        put(ws, r, 1, row["share_verified"], fill="check", fmt="0%")
        put(ws, r, 2, row["savings"], fill="check", fmt="$#,##0")
        for ci, (name, _) in enumerate(scen, start=3):
            put(ws, r, ci, row[name], fill="check", fmt="0")

    # reconciliation
    h = business.headline()
    r += 2
    r = section(ws, r, "F. Reconciliation with the submitted business case", 6)
    lines = [
        f"The submitted business case used ${business.SUBMITTED_RUN_COST:,.0f} a year to run: the team's estimate for "
        "hosting the two voice models only.",
        f"The production agentic platform is estimated at about ${h['run_full'] / 1000:,.0f}k a year at full scale "
        f"({full['peak_concurrent_calls']} peak concurrent calls) and about ${h['run_pilot'] / 1000:,.0f}k for a "
        "one-queue pilot. It is higher mainly because of the streaming-ASR GPUs and high availability.",
        "Streaming ASR is the largest line. It largely disappears if the contact-centre platform already provides "
        "real-time transcription that Shield can subscribe to.",
        f"Payback on the total build (${h['total_build']:,.0f}) stays about "
        f"{h['payback_full_scale_all_verified']:.0f} days at full scale with every transfer verified, about "
        f"{h['payback_full_scale_half_verified'] / 7:.0f} weeks with half verified, and under 6 months in the "
        f"harshest case shown (30% verified, run cost x2: {h['payback_stress_x2_30pct']:.0f} days).",
        "The value driver to track is the share of transfers that arrive verified: it needs consented voiceprint "
        "enrolment and a matched voice. The fraud-loss upside (illustrative $12.6M a year with mock inputs) is not "
        "included in the payback.",
        "All prices are approximate on-demand list prices: check the GCP pricing calculator. Committed-use discounts "
        "reduce the GPU and CPU lines.",
    ]
    for t in lines:
        r += 1
        put(ws, r, 1, "- " + t, fill="note")
        ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=6)
        ws.row_dimensions[r].height = 30
    ws.freeze_panes = "B5"
    landscape(ws)


# ---- sheet 6: Challenge & answers -------------------------------------------------------------------------------
def challenges(secs: float) -> list[tuple[str, str, str, str]]:
    h = business.headline()
    full = business.run_cost()
    abl = ABLATION["summary"]
    return [
        # Architecture lead
        ("Architecture lead", "Isn't this just a pipeline with an LLM on top? Why call it agents?",
         "The scoring is deliberately a pipeline: deterministic and tested. The agency is in what changes turn by turn: "
         "which check to ask, when to push to the owner's phone, when to hand to the Concierge, what to hand over, and "
         "what to retrain. Each agent owns a goal, tools, state and a fallback, and switching any one off produces a "
         "wrong or degraded outcome.",
         "Sheet Ablation; agentic/shield_agents/graph.py"),
        ("Architecture lead", "Why LangGraph?",
         "An explicit state machine (auditable edges, not free-form chat between agents), parallel fan-out and fan-in, "
         "a checkpoint per call so a transfer continues the same state, human-approval interrupts and LangSmith "
         "tracing. The LLM provider is swappable (LangChain init_chat_model).",
         "graph.py; agents/human_review.py; llm.py"),
        ("Architecture lead", "Can it keep up in real time?",
         "Models and rules sit in the per-turn path; LLM work is asynchronous and never blocks a decision. Target: risk "
         "on screen within 1 s of the caller stopping (ASR <= 300 ms, both voice models <= 150 ms on an L4, rules "
         f"<= 30 ms). These are targets to load-test in the pilot. Measured today: the agent graph replays all seven "
         f"calls in {secs:.2f} s on a laptop (stored scores, rules only), so orchestration overhead is negligible.",
         "DESIGN.md §7 latency budget; sheet Use-case coverage"),
        ("Architecture lead", "What happens if Shield fails mid-call?",
         "Fail-safe: Shield listens to a forked copy of the audio and is never in the media path. If any part is down, "
         "the agent's screen says 'Shield unavailable: standard verification' and the call proceeds as today.",
         "DESIGN.md §7 Resilience"),
        ("Architecture lead", "Why GKE and not Cloud Run?",
         "Long-lived audio streams, GPU pooling for streaming ASR and the voice models (Triton batching across calls), "
         "dedicated node pools and private connectivity to the contact centre. Batch learning-loop jobs fit Vertex AI "
         "Pipelines, CronJobs or Cloud Run.",
         "DESIGN.md §7; draw.io page 4"),
        ("Architecture lead", "Do we have to change the contact-centre platform?",
         "No. Shield needs an audio fork (SIPREC from the session border controller, or the platform's audio-stream "
         "API), CTI events and attached data for the trust token, and a panel in the agent desktop. Existing systems "
         "stay the source of truth.",
         "DESIGN.md §7 Components; draw.io page 3"),
        ("Architecture lead", "How does the verification survive a transfer?",
         "Call state is checkpointed per call ID (Memorystore for Redis) and the Scribe's trust token travels in the "
         "CTI attached data, so the receiving agent sees 'verified, no re-verification' or exactly why not.",
         "state.py; agents/scribe.py; DESIGN.md §4"),
        ("Architecture lead", "How does it scale?",
         f"Agents are stateless pods scaled on Pub/Sub backlog; GPUs scale on queue latency. At the sizing assumptions "
         f"({full['peak_concurrent_calls']} peak concurrent calls): {full['gpus']} L4 GPU nodes and "
         f"{full['cpu_nodes']} CPU nodes, all inputs editable.",
         "Sheet Sizing & cost"),
        # AI/ML lead
        ("AI/ML lead", "Why is the Risk Arbiter not an LLM?",
         "A decision that can hold a customer's account must be reproducible and explainable for audit and model-risk "
         "review: same evidence, same risk, every time, with its top reasons. pytest asserts the seven outcomes, and "
         "the agent team matches the engine turn for turn.",
         "vshield/fusion.py; agentic/tests/test_agents.py"),
        ("AI/ML lead", "How do you stop the LLM hallucinating?",
         "The LLM never sets risk. The Supervisor's choice must be on the Arbiter's allowed list; Conversation cues must "
         "quote the transcript word for word; the Scribe's summary must state the exact risk % and match the action. "
         "Anything else is rejected and the rules answer is used. Shield runs fully without an LLM.",
         "agents/supervisor.py, conversation_analyst.py, scribe.py; agentic/tests"),
        ("AI/ML lead", "How accurate are the voice models really?",
         "Held-out LibriSpeech test-clean through a simulated phone line: all 82 fakes from known generators flagged, "
         "0 of 120 real voices flagged, voiceprint equal error rate 0.7%, 0 of 2,280 same-gender impostor pairs "
         "accepted. Limits: small read-speech sets, G.711 only, known generators. Not production accuracy.",
         "reports/eval.json"),
        ("AI/ML lead", "Modern commercial AI voices fool the detector, don't they?",
         "Yes. Today's detector caught 1 of 32 modern AI voices (GPT, Gemini, Grok, app clones) at zero false alarms "
         "on held-out real clips. That is why Shield layers the voiceprint, the conversation, the liveness phrase and "
         "the owner's phone: in the 'Real or clone?' test the app clone that fooled the detector (11% synthetic) was "
         "stopped by the voiceprint (0.30).",
         "Jegan review (internal); SVP game scores"),
        ("AI/ML lead", "What about Jegan's improved detector?",
         "At the same false-alarm rate it caught 18 of 32 modern fakes against 1 of 32 today, but on the same 20 clips "
         "it was tuned on (in-sample) and with a thin margin. It enters as a challenger in shadow mode and is promoted "
         "only by the Model Steward's rule. AASIST3 is pre-release and needs Tech Coach approval.",
         "Learning loop (Model Steward); registry.py"),
        ("AI/ML lead", "Voice clones improve every month. How does Shield keep up?",
         "The Red Team scores each new open-source generator's fakes weekly (synthetic or consented voices only) and "
         "adds the misses to a hard-case set; the Model Steward promotes better detectors only with held-out "
         "evidence and a sign-off. The liveness phrase and the owner's phone do not depend on spotting audio artefacts.",
         "Sheet Agents (learning loop); DESIGN.md §6"),
        ("AI/ML lead", "What about false alarms on real customers?",
         "Shield steps up, never refuses or hangs up. Measured: 0 of 120 real phone-line clips flagged as synthetic; "
         "2 of 120 genuine clips fell below the 0.70 voiceprint line and would get one identity question. The "
         "Calibrator holds the false-alarm budget weekly.",
         "reports/eval.json; sheet Guardrails & autonomy"),
        ("AI/ML lead", "How does the learning loop avoid overfitting and feedback loops?",
         "Thresholds are tuned on a calibration split and reported on a held-out split; only matured labels are used "
         "(fraud confirmed, 30-day complaint window); challengers run in shadow; the seven use cases are a regression "
         "gate; the Calibrator proposes and a person approves.",
         "DESIGN.md §6"),
        ("AI/ML lead", "Is an ablation on seven scripted calls meaningful?",
         "It shows the mechanism, not statistics: each agent covers a failure the others miss (e.g. without Voice "
         f"Forensics the bill negotiator proceeds; without the Conversation Analyst the customer's AI assistant goes "
         f"to Fraud). Limits: seven scripted calls, scripted timing, and checks count only if Shield asked for them. "
         f"Shadow mode measures it on real traffic.",
         f"Sheet Ablation ({sum(s['wrong'] for s in abl.values())} wrong, "
         f"{sum(s['degraded'] for s in abl.values())} degraded outcomes across the switched-off runs)"),
        ("AI/ML lead", "Why open models rather than a vendor API?",
         "They run inside our perimeter (voice is biometric data), with no per-call licence, and they are swappable. "
         "LangChain keeps the LLM provider-agnostic; open protocols (MCP for tools, A2A for agent-to-agent) avoid "
         "lock-in.",
         "DESIGN.md §7; llm.py"),
        # Business & Finance
        ("Business & Finance", "The submitted case said $2,000 a year to run; this says much more. Which is it?",
         f"The $2,000 was the team's estimate for hosting the two models. The full production agentic platform "
         f"(streaming-ASR GPUs, high availability, managed services, optional LLM) is about "
         f"${h['run_full'] / 1000:,.0f}k a year at full scale and about ${h['run_pilot'] / 1000:,.0f}k for a one-queue "
         f"pilot. Streaming ASR is the largest line and largely disappears if the platform already transcribes in real "
         f"time. Payback stays about {h['payback_full_scale_all_verified']:.0f} days.",
         "Sheet Sizing & cost, section F"),
        ("Business & Finance", "$2.28M assumes every transfer arrives verified. Is that realistic?",
         f"No, and the sheet shows it. Verification needs a consented voiceprint and a matched voice. At half the "
         f"transfers verified the saving is ${h['savings_half'] / 1e6:.2f}M a year and payback about "
         f"{h['payback_full_scale_half_verified'] / 7:.0f} weeks; at 30% with double the run cost, about "
         f"{h['payback_stress_x2_30pct'] / 30:.0f} months. Enrolment coverage is the number to track.",
         "Sheet Sizing & cost, section E"),
        ("Business & Finance", "What does the agentic layer add to the build cost?",
         f"{business.agentic_build()[0]} developer and {business.agentic_build()[1]} business hours, about "
         f"${h['agentic_build']:,.0f} on top of the ${h['base_build']:,.0f} base build (sprint rate card): "
         f"${h['total_build']:,.0f} in total.",
         "Sheet Sizing & cost, section C"),
        ("Business & Finance", "What is the fraud-loss upside?",
         "Illustrative only: 10,000 attempts a month x $150, caught 25% -> 95% = $12.6M a year with mock inputs, to be "
         "replaced with the fraud team's data. It is not in the payback.",
         "vshield/impact.py (FRAUD_WHAT_IF)"),
        ("Business & Finance", "Why build rather than buy a voice-security product?",
         "Commercial voice-authentication and deepfake-detection products exist and may be strong. Shield's agent "
         "layer is vendor-neutral: a vendor detector plugs in as a Voice Forensics tool and competes in "
         "champion/challenger on our own calls. The orchestration, policy, handoff and learning loop are needed "
         "either way.",
         "registry.py (Voice Forensics, Model Steward)"),
        ("Business & Finance", "How will we prove the value in the pilot?",
         "Shadow mode on the SIM-change and port-out queue: re-verification rate and handle time after transfer "
         "against the Looker chip_cs Handoffs baseline, Shield flags against confirmed fraud, and the false-alarm rate.",
         "Sheet Roadmap & asks"),
        # Security / Privacy / Legal
        ("Security, Privacy & Legal", "Voiceprints are biometric data. How are they protected?",
         "Enrol only with explicit consent; encrypt with CMEK and a Cloud HSM key; retention policy; VPC Service "
         "Controls perimeter; review state biometric laws (e.g. Illinois BIPA) before the pilot. The prototype uses "
         "only open (LibriSpeech) and synthetic voices, fictional accounts and 555 numbers.",
         "DESIGN.md §5, §7, §10"),
        ("Security, Privacy & Legal", "Does customer PII reach the LLM or the traces?",
         "Redact with Cloud DLP before any LLM call and before tracing; run the LLM self-hosted (NVIDIA NIM) or in our "
         "project via Vertex AI and Private Service Connect; self-host LangSmith on GKE or use SaaS with redaction. "
         "The LLM is optional.",
         "DESIGN.md §5, §7"),
        ("Security, Privacy & Legal", "Can a caller manipulate the LLM by what they say (prompt injection)?",
         "The transcript is data in the prompt. The LLM can only pick an action from the Arbiter's allowed list and "
         "its text is validated; it never sets risk, approves anything or changes an account.",
         "agents/supervisor.py (_validate)"),
        ("Security, Privacy & Legal", "The Red Team clones voices. Is that allowed?",
         "Only synthetic voices or voices of people who gave written consent; generated audio stays inside the "
         "perimeter and is used only for testing.",
         "registry.py (Red Team); project rule: written consent for any cloned voice"),
        ("Security, Privacy & Legal", "Which tools still need approval?",
         "NVIDIA NeMo, Riva, Triton and NIM; the Hugging Face models (Spectra-AASIST; AASIST3 is pre-release); "
         "LangChain, LangGraph and LangSmith; and the LLM. All need Tech Coach approval before production depends on "
         "them.",
         "DESIGN.md §10"),
        # Care operations
        ("Care operations", "Will agents trust it and use it?",
         "One line on screen: risk, verdict and the next check with words to read. Approvals are one click, and "
         "Shield never forces a hang-up. Shadow mode first, then advise; the agents' thumbs up or down feeds the "
         "learning loop.",
         "Sheet Guardrails & autonomy"),
        ("Care operations", "A caller says their phone was stolen. Doesn't the owner push go to the thief?",
         "For a SIM change or port-out with a lost or stolen phone claim, the owner confirmation must use another "
         "channel on file (email, the app on another device) or an ID check, not the push. Policy to agree with Fraud "
         "operations. The 'new number abroad' call shows the alternative: voiceprint and liveness cleared him with no "
         "push.",
         "Use-case coverage: Genuine, new number abroad"),
        ("Care operations", "What if the customer's own AI assistant calls?",
         "It is not treated as fraud. The Concierge asks the customer to approve it on their phone; once approved, the "
         "assistant gets account information only; credits, SIM and account changes still need the customer.",
         "agents/concierge.py; Use-case coverage: Customer's AI assistant"),
        ("Care operations", "Do the extra checks add handle time?",
         "Checks are suggested only at STEP_UP or ESCALATE. Genuine customers with a matched voiceprint proceed without "
         "extra questions, and the trust token saves 60-90 s on every verified transfer.",
         "Use-case coverage: Genuine customer"),
    ]


def sheet_challenges(wb: Workbook, secs: float) -> None:
    ws = wb.create_sheet("Challenge & answers")
    cols = ["#", "Audience", "Challenge", "Short answer", "Evidence"]
    w = [4, 18, 40, 80, 34]
    widths(ws, w)
    r = title(ws, "Challenge and answers",
              "the questions architecture, AI, business, security and operations leads are likely to ask, with a "
              "short honest answer and where the evidence is. Limits are stated, not hidden.", len(cols))
    header(ws, r, cols)
    head_row = r
    for n, (aud, q, a, ev) in enumerate(challenges(secs), start=1):
        r += 1
        vals = [n, aud, q, a, ev]
        for ci, v in enumerate(vals, start=1):
            put(ws, r, ci, v)
        ws.cell(row=r, column=3).font = font(bold=True)
        ws.cell(row=r, column=5).fill = FILL["note"]
        row_height(ws, r, [str(v) for v in vals], w)
    ws.freeze_panes = ws.cell(row=head_row + 1, column=3)
    ws.auto_filter.ref = f"A{head_row}:{get_column_letter(len(cols))}{r}"
    landscape(ws)


# ---- sheet 7: Roadmap & asks ------------------------------------------------------------------------------------
ROADMAP = [
    ("1. Prototype", "Done (Nov 2026)",
     "Seven use cases, two real voice models on real audio, evaluation, value case; Great 8 award.",
     "Seven outcomes verified by tests; measured evaluation with stated limits.", "-"),
    ("2. Agentic prototype", "This branch (indicative 4-6 weeks to harden)",
     "LangGraph agent team on the verified engine; LangChain tools; optional LLM with guardrails; human approval "
     "step; ablation; learning loop v0; LangSmith tracing; design, diagrams, this workbook.",
     "Agents match the engine on every turn of all seven calls; every agent's ablation shows a loss; guardrail tests "
     "pass with and without an LLM.",
     "Tech Coach approval: LangChain, LangGraph, LangSmith and the LLM."),
    ("3. Shadow pilot", "One quarter (indicative)",
     "One high-risk queue (SIM change and port-out): audio fork, streaming ASR, Triton, agents on GKE, no output on "
     "the agent's screen. Outcomes labelled.",
     "False-alarm rate within the agreed budget on real traffic; risk on screen <= 1 s p95; outcome labels flowing; "
     "share of callers with a consented voiceprint measured.",
     "Sponsor; audio-fork access; privacy and biometric-consent review; consented enrolment approach; Looker chip_cs "
     "Handoffs baseline; GCP project."),
    ("4. Advise", "After shadow exit criteria",
     "Risk, verdict, next check and handoff card on the pilot queue's agent screens.",
     "Agents accept the hints; re-verification after transfer and handle time down against the Looker baseline.",
     "Care operations: agent-desktop change and training."),
    ("5. Act with approval", "After advise proves itself",
     "Owner push, holds on high-risk changes and fraud referrals by one click; trust token on transfers.",
     "Fraud caught against referrals; zero unapproved customer-affecting actions; false-alarm budget held.",
     "Model-risk sign-off (promotion rule, budget); Fraud operations process; stolen-phone channel policy."),
    ("6. More doors", "Per business case",
     "IT help-desk password and MFA resets; a supervised front door (API / A2A) for customers' AI assistants; other "
     "care queues.",
     "A business case and owner per door; same agents, different Gatekeeper and policy.",
     "Owners for each door."),
]


def sheet_roadmap(wb: Workbook) -> None:
    ws = wb.create_sheet("Roadmap & asks")
    cols = ["Phase", "Timing", "Deliverables", "Exit criteria (measurable)", "Asks"]
    w = [22, 22, 56, 52, 44]
    widths(ws, w)
    r = title(ws, "Roadmap and asks",
              "each phase earns the next: it starts only when the previous phase's exit criteria are met. Timings are "
              "indicative.", len(cols))
    header(ws, r, cols)
    head_row = r
    for vals in ROADMAP:
        r += 1
        for ci, v in enumerate(vals, start=1):
            put(ws, r, ci, v)
        ws.cell(row=r, column=1).font = font(bold=True)
        ws.cell(row=r, column=5).fill = FILL["human"] if vals[4] != "-" else FILL["note"]
        if vals[0].startswith("2."):
            ws.cell(row=r, column=1).font = font(bold=True, color=RED)
        row_height(ws, r, list(vals), w)
    ws.freeze_panes = ws.cell(row=head_row + 1, column=2)
    landscape(ws)


def main() -> None:
    states, secs = replay_all()
    wb = Workbook()
    sheet_agents(wb)
    sheet_ablation(wb)
    sheet_coverage(wb, states, secs)
    sheet_guardrails(wb)
    sheet_sizing(wb)
    sheet_challenges(wb, secs)
    sheet_roadmap(wb)
    wb.calculation.fullCalcOnLoad = True          # formulas have no cached values: calculate on open
    wb.properties.title = "Deepfake Voice Shield: agent team"
    wb.properties.creator = "Deepfake Voice Shield team"
    OUT.parent.mkdir(parents=True, exist_ok=True)
    wb.save(OUT)
    print(f"Wrote {OUT} ({len(wb.sheetnames)} sheets: {', '.join(wb.sheetnames)})")


if __name__ == "__main__":
    main()
