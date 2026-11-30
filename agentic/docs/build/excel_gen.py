"""Build agentic/docs/Shield_phase1.xlsx: agents, decision table, demo results (run live through the graph), roadmap.

    .venv/bin/python docs/build/excel_gen.py
"""
from __future__ import annotations

import sys
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side

DOCS = Path(__file__).resolve().parents[1]
AGENTIC = DOCS.parent
sys.path.insert(0, str(AGENTIC))
import shield  # noqa: E402,F401
from shield import ivr, policy  # noqa: E402
from shield.graph import screen  # noqa: E402
from vshield.session import list_calls, load_call  # noqa: E402

OUT = DOCS / "Shield_phase1.xlsx"
HEAD = PatternFill("solid", fgColor="141414")
WRAP = Alignment(wrap_text=True, vertical="top")
THIN = Border(bottom=Side(style="thin", color="DDDDDD"))
ACTION_FILL = {"PROCEED": "E6F4EA", "VERIFY": "FFF3E0", "ESCALATE": "FDECEC", "CONSENT": "E8F0FE",
               "STANDARD": "F4F4F4"}

AGENTS = [
    ["IVR API integration layer", "Rules / API", "Caller picks an IVR option",
     "Receive the IVR request (POST /ivr/screen); check the option is screened (pilot: 7 save desk); collect the "
     "~15 s sample (phrase repeat + reason for calling), caller ID and account.",
     "Option, screened?, 15 s sample, transcript, account",
     "Not an agent: a thin integration layer. It is the single entry point, so the IVR vendor integrates once.",
     "If Shield is down or slow (> 2 s) the IVR routes the call as today (fail-safe).", "shield/agents/orchestrator.py "
     "(ivr_intake), shield/api.py, shield/ivr.py"],
    ["Orchestrator", "Rules (not an LLM)", "After the intake and after each agent",
     "Decide which agent runs next: Synthetic Voice Agent first, Similarity Agent only when the voice is not clearly "
     "AI, then the Recommendation Agent.",
     "state.next (the route) + one trace line explaining why",
     "Deterministic routing is predictable, cheap and auditable; it saves the similarity call for clear AI voices "
     "and makes adding phase-2 agents a routing change, not a rewrite.",
     "Fixed rules; nothing to fall back from.", "shield/agents/orchestrator.py"],
    ["Synthetic Voice Agent", "ML: Spectra-AASIST", "Always, first",
     "Is this a real human voice? Spoof probability 0-100 %. >= 70 % AI voice; 50-70 % not sure; < 50 % human.",
     "spoof_probability, verdict",
     "Catches AI bots and voice clones, including clones that fool the voiceprint (97 % of our clones did). "
     "Without it a voiceprint pass would let a clone in.",
     "Model unavailable -> the call is handled with standard verification (fail-safe). AASIST3 ensemble in shadow.",
     "shield/agents/voice.py"],
    ["Similarity Agent", "ML: NVIDIA TitaNet-Large", "Only when the voice is not clearly AI (spoof < 70 %)",
     "Is it the account holder? Cosine similarity to the enrolled voiceprint. >= 0.70 match; 0.55-0.70 weak; "
     "<= 0.55 someone else.",
     "voice_similarity, verdict",
     "Catches human impostors and bill negotiators: real people the synthetic detector rightly calls human "
     "(spoof 1-3 %), whose voiceprint is ~0.",
     "No voiceprint on file -> normal verification + push; offer enrollment with consent.",
     "shield/agents/voice.py"],
    ["Recommendation Agent", "Rules + optional LLM", "Last",
     "Apply the decision table (policy.py) for the action and next step; write the story for the care agent "
     "(LLM, checked, or template); build the handoff card and the trust token.",
     "Action, story, spoof results, next step, handoff card, trust token",
     "Turns two model scores into one instruction a care agent can follow in seconds, and the trust token removes "
     "re-verification on transfer (the 60-90 s per transfer in the business case).",
     "LLM down, unapproved or unsafe answer -> template story. The LLM never changes the action.",
     "shield/agents/recommendation.py, shield/policy.py"],
]

ROADMAP = [
    ["Phase 1 (this build)", "IVR screening with 3 agents + orchestrator", "Pilot on option 7 (save desk)",
     "Stops AI bargaining bots and voice clones before they reach an agent; verified callers skip re-verification."],
    ["Phase 2", "In-call checks", "Conversation Analyst (bot timing, scripts, AI disclosure), Verifier (liveness "
     "phrase, account-history question, owner push), Gatekeeper (caller-ID and account risk before answer)",
     "Catches attackers who pass the IVR sample; all 8-agent code is in git tag agentic-8-agent-snapshot."],
    ["Phase 3", "Learning loop", "Outcome Collector, Calibrator, Red Team, Model Steward; promote the AASIST3 "
     "ensemble only after a held-out test and Tech Coach approval", "Keeps catch rates up as voice generators change."],
]


def sheet(wb, title, header, rows, widths, fill_col=None):
    ws = wb.create_sheet(title)
    ws.append(header)
    for c in ws[1]:
        c.font, c.fill, c.alignment = Font(bold=True, color="FFFFFF"), HEAD, WRAP
    for r in rows:
        ws.append(r)
    for i, w in enumerate(widths):
        ws.column_dimensions[chr(65 + i)].width = w
    for row in ws.iter_rows(min_row=2):
        for c in row:
            c.alignment, c.border = WRAP, THIN
        if fill_col is not None and row[fill_col].value in ACTION_FILL:
            row[fill_col].fill = PatternFill("solid", fgColor=ACTION_FILL[row[fill_col].value])
            row[fill_col].font = Font(bold=True)
    ws.freeze_panes = "A2"
    return ws


def main() -> None:
    wb = Workbook()
    wb.remove(wb.active)
    sheet(wb, "Agents", ["Agent", "Kind", "Runs when", "Responsibility", "Outputs", "Why it is needed",
                         "Fallback", "Code"], AGENTS, [24, 18, 22, 50, 28, 52, 38, 30])
    when = {"VERIFIED": f"spoof < {policy.UNSURE_AT:.0%} and voiceprint >= {policy.MATCH_AT:.2f}",
            "AI_ASSISTANT": f"spoof >= {policy.AI_VOICE_AT:.0%} and the caller says it is an AI assistant",
            "AI_VOICE": f"spoof >= {policy.AI_VOICE_AT:.0%}",
            "UNSURE": f"{policy.UNSURE_AT:.0%} <= spoof < {policy.AI_VOICE_AT:.0%} (any voiceprint)",
            "WEAK_MATCH": f"spoof < {policy.UNSURE_AT:.0%} and voiceprint {policy.NOT_HOLDER_AT:.2f}-"
                          f"{policy.MATCH_AT:.2f}",
            "NOT_HOLDER": f"spoof < {policy.UNSURE_AT:.0%} and voiceprint <= {policy.NOT_HOLDER_AT:.2f}",
            "NO_VOICEPRINT": f"spoof < {policy.UNSURE_AT:.0%}, no voiceprint on file",
            "NOT_SCREENED": "IVR option not in the pilot"}
    sheet(wb, "Decision table", ["When", "Action", "Outcome", "Next step for the care agent", "Verified on transfer"],
          [[when[k], a, lbl, nxt, "yes" if v else "no"] for k, (a, lbl, nxt, v) in policy.OUTCOMES.items()],
          [40, 13, 36, 80, 14], fill_col=1)
    rows = []
    for cid in list_calls():
        call, s = load_call(cid), screen(cid, llm=None)
        sim = (s.get("similarity") or {}).get("voice_similarity")
        rows.append([cid, call["title"], f"{s['ivr']['option']} {s['ivr']['option_name']}", s["ivr"]["sample_seconds"],
                     round(s["synthetic"]["spoof_probability"], 2), "skipped" if sim is None else round(sim, 2),
                     s["decision"]["action"], s["decision"]["label"], call["ground_truth"]])
    ws = sheet(wb, "Demo results", ["Call", "Scenario", "IVR option", "Sample (s)", "Spoof probability",
                                    "Voiceprint", "Action", "Outcome", "Ground truth"], rows,
               [20, 44, 34, 10, 12, 11, 12, 38, 18], fill_col=6)
    ws.append([])
    ws.append(["Scores: real Spectra-AASIST and TitaNet runs on each call's real audio (LibriSpeech humans, a "
               "Chatterbox clone, Kokoro TTS). Seven demo calls; not production accuracy."])
    sheet(wb, "Roadmap", ["Phase", "What", "Scope", "Why"], ROADMAP, [20, 34, 70, 60])
    menu = [[o, n, ", ".join(sorted(i)), "yes" if o in ivr.SCREENED else "no"] for o, (n, i) in ivr.MENU.items()]
    sheet(wb, "IVR menu", ["Option", "Name", "IVR intents", "Screened in this run"], menu, [8, 44, 30, 18])
    wb.save(OUT)
    print("wrote", OUT.relative_to(AGENTIC.parent))


if __name__ == "__main__":
    main()
