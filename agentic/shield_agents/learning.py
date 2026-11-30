"""The learning loop: offline agents that run after calls and make next week's Shield better (LangGraph).

    START ─► outcome_collector ─► calibrator ─► red_team ─► model_steward ─► report ─► sign_off ─► END

Prototype data: outcomes come from replaying the seven calls (their ground truth stands in for fraud-case labels); the
Calibrator and Red Team use the per-clip scores in reports/eval.json (dev-clean to calibrate, test-clean held out);
the Model Steward compares today's detector with Jegan's ensemble from the documented review. Nothing is applied
automatically: changes are proposals, and the model-risk owner signs off (LangGraph interrupt).

    python -m shield_agents.learning [--approve]
"""
from __future__ import annotations

import json
from datetime import date
from typing import Annotated, TypedDict
import operator

import numpy as np
from langchain_core.runnables import RunnableConfig
from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt

from vshield import session

from . import AGENTIC, REPO
from .graph import run_call
from .llm import ask_json, get_llm

EVAL = REPO / "reports" / "eval.json"
REPORT = AGENTIC / "reports" / "learning_report.md"
FALSE_ALARM_BUDGET = 0.01          # at most 1 % of real callers flagged as synthetic (agreed with model risk)
VOICEPRINT_MATCH = 0.70

# Documented results that are not in reports/eval.json (internal review, 2026-11-27). Small and in-sample: shadow only.
CHALLENGER = {
    "name": "Spectra-AASIST + AASIST3 ensemble, worst 4 s window (Jegan)",
    "modern_fakes_caught": (18, 32), "champion_modern_fakes_caught": (1, 32),
    "heldout_real_flagged": (0, 240), "shield_eval_fakes_caught": (161, 164),
    "champion_shield_eval_fakes_caught": (164, 164),
    "modern_set_is_heldout": False,       # the 16 clips x 2 channels were used to tune the refinements
    "tech_coach_approved": False,         # AASIST3 is a pre-release model
}
KNOWN_GAPS = [
    "Modern commercial AI voices (GPT, Gemini, Grok voice modes, consumer clone apps): today's detector caught 1 of 32 "
    "at zero false alarms (internal review, 16 clips x 2 channels)",
    "A consumer-app clone in the SVP 'Real or clone?' test: detector 11 % synthetic (missed); the voiceprint caught it "
    "(0.30)",
    "Evaluation is read speech through a simulated G.711 phone line; no AMR-NB/Opus, no packet loss yet",
]


class LoopState(TypedDict, total=False):
    outcomes: dict
    calibration: dict
    red_team: dict
    steward: dict
    report: str
    sign_off: dict
    trace: Annotated[list, operator.add]


def _note(agent: str, text: str) -> dict:
    return {"agent": agent, "text": text}


def outcome_collector(state: LoopState) -> dict:
    """Label every decision with what really happened (here: the calls' ground truth)."""
    rows = []
    for c in session.list_calls():
        call = session.load_call(c)
        st = run_call(c, llm=None)
        f = st["history"][-1]
        rows.append({"call": c, "truth": call["ground_truth"], "expected": call["expected_action"],
                     "action": f["action"], "risk": round(f["risk"]), "correct": f["action"] == call["expected_action"],
                     "human_override": False})
    ok = sum(r["correct"] for r in rows)
    return {"outcomes": {"rows": rows, "correct": ok, "total": len(rows)},
            "trace": [_note("Outcome Collector", f"{ok}/{len(rows)} decisions match their outcome; 0 human overrides")]}


def calibrator(state: LoopState) -> dict:
    """Synthetic-voice threshold within the false-alarm budget, set on dev-clean and checked on held-out test-clean."""
    ev = json.loads(EVAL.read_text())
    current = ev["decision_points"]["synthetic_voice"]
    out, lines = {}, []
    for ch in ("telephone", "clean"):
        dev = ev["splits"]["dev-clean"]["channels"][ch]["synthetic_voice"]["scores"]
        test = ev["splits"]["test-clean"]["channels"][ch]["synthetic_voice"]["scores"]
        # the lowest threshold that keeps dev-clean false alarms within budget (rounded up to 0.05)
        q = float(np.quantile(dev["real"], 1 - FALSE_ALARM_BUDGET))
        proposed = min(0.95, max(0.05, np.ceil(q / 0.05) * 0.05))
        fakes = {g: s for g, s in test.items() if g != "real"}

        def rates(th):
            fa = float(np.mean(np.array(test["real"]) >= th))
            caught = {g: float(np.mean(np.array(s) >= th)) for g, s in fakes.items()}
            return fa, caught
        fa_now, caught_now = rates(current)
        fa_new, caught_new = rates(proposed)
        vp = ev["splits"]["test-clean"]["channels"][ch]["voiceprint"]
        genuine_below = int(np.sum(np.array(vp["scores"]["same_speaker"]) < VOICEPRINT_MATCH))
        change = fa_new <= FALSE_ALARM_BUDGET and min(caught_new.values()) > min(caught_now.values())
        out[ch] = {"current": current, "proposed": round(float(proposed), 2), "false_alarms_now": fa_now,
                   "false_alarms_proposed": fa_new, "caught_now": caught_now, "caught_proposed": caught_new,
                   "propose_change": bool(change), "voiceprint_genuine_below_match": genuine_below,
                   "voiceprint_genuine_total": len(vp["scores"]["same_speaker"]),
                   "voiceprint_impostor_max": vp.get("impostors", {}).get("max")}
        lines.append(f"{ch}: threshold {current} keeps false alarms at {fa_now:.1%} (budget {FALSE_ALARM_BUDGET:.0%}) and "
                     f"catches every known generator ({min(caught_now.values()):.0%} at worst); "
                     + ("proposes " + str(out[ch]["proposed"]) if change else "no change proposed"))
    return {"calibration": out, "trace": [_note("Calibrator", l) for l in lines]}


def red_team(state: LoopState) -> dict:
    """Catch rate per generator on held-out audio; known gaps become the hard-case set."""
    ev = json.loads(EVAL.read_text())
    tel = ev["splits"]["test-clean"]["channels"]["telephone"]
    per_gen = tel["synthetic_voice"]["detection_rate"]
    fooled, flagged = tel["clones_fooling_voiceprint"], tel["of_those_flagged_synthetic"]
    lines = [f"Phone line, held-out: {', '.join(f'{g} {r:.0%}' for g, r in per_gen.items())} caught",
             f"{fooled} of 32 clones fooled the voiceprint; the detector flagged {flagged} of those",
             f"Hard-case set: {len(KNOWN_GAPS)} known gaps (modern commercial voices first)"]
    return {"red_team": {"per_generator": per_gen, "clones_fooling_voiceprint": fooled,
                         "of_those_flagged": flagged, "known_gaps": KNOWN_GAPS},
            "trace": [_note("Red Team", l) for l in lines]}


def model_steward(state: LoopState) -> dict:
    """Champion/challenger: promote only with held-out evidence, no regression and a sign-off."""
    c = CHALLENGER
    rules = [
        ("Catches more fakes at the same false-alarm rate", c["modern_fakes_caught"][0] > c["champion_modern_fakes_caught"][0]
         and c["heldout_real_flagged"][0] == 0),
        ("Measured on held-out data", c["modern_set_is_heldout"]),
        ("No regression on Shield's evaluation fakes",
         c["shield_eval_fakes_caught"][0] >= c["champion_shield_eval_fakes_caught"][0]),
        ("The 7 verified use cases still pass with the challenger", None),   # not wired into the calls yet
        ("Tools approved (Tech Coach)", c["tech_coach_approved"]),
    ]
    promote = all(ok is True for _, ok in rules)
    decision = "PROMOTE (pending sign-off)" if promote else "KEEP the champion; run the challenger in SHADOW"
    nxt = ["Collect 30-50 consented phone conversations as a held-out real-voice set",
           "Re-measure the challenger at the same false-alarm budget on that set",
           "Ask the Tech Coach to approve AASIST3"]
    mark = {True: "PASS", False: "FAIL", None: "NOT RUN"}
    lines = [f"{mark[ok]}: {name}" for name, ok in rules] + [f"Decision: {decision}"]
    return {"steward": {"challenger": c, "rules": [{"rule": n, "result": mark[ok]} for n, ok in rules],
                        "decision": decision,
                        "next_steps": nxt},
            "trace": [_note("Model Steward", l) for l in lines]}


def _template(state: LoopState) -> str:
    o, cal, rt, st = state["outcomes"], state["calibration"], state["red_team"], state["steward"]
    tel = cal["telephone"]
    lines = [f"# Shield learning loop: weekly report ({date.today()})", "",
             "## Decisions vs outcomes",
             f"- {o['correct']}/{o['total']} decisions match their outcome (replayed demo calls; ground truth as labels).",
             "", "## Calibration (dev-clean to set, test-clean held out, phone line)",
             f"- Synthetic-voice threshold {tel['current']}: {tel['false_alarms_now']:.1%} of real voices flagged "
             f"(budget {FALSE_ALARM_BUDGET:.0%}); known generators caught: "
             + ", ".join(f"{g} {r:.0%}" for g, r in tel["caught_now"].items()) + ".",
             f"- Proposed threshold {tel['proposed']}: "
             + ("change proposed for sign-off." if tel["propose_change"] else "no gain, no change proposed."),
             f"- Voiceprint match line {VOICEPRINT_MATCH}: {tel['voiceprint_genuine_below_match']} of "
             f"{tel['voiceprint_genuine_total']} genuine phone clips fall below it (they get one identity question); "
             f"closest impostor {tel['voiceprint_impostor_max']}.", "",
             "## Red team",
             *[f"- Known gap: {g}" for g in rt["known_gaps"]], "",
             "## Champion / challenger",
             f"- Challenger: {st['challenger']['name']}",
             *[f"- {r['result']}: {r['rule']}" for r in st["rules"]],
             f"- **Decision: {st['decision']}**",
             *[f"- Next: {n}" for n in st["next_steps"]], "",
             "_Limits: small read-speech sets, simulated G.711 phone line, known generators, replayed demo calls._"]
    return "\n".join(lines)


def report(state: LoopState, config: RunnableConfig) -> dict:
    """The weekly report. Numbers always come from the agents above; an LLM may add a short executive summary."""
    body = _template(state)
    llm, summary, lines = get_llm(config), None, []
    if llm is not None:
        out, err = ask_json(llm, "You write a 3-sentence executive summary of a fraud-model weekly report for a senior "
                                 "manager. Use only the facts in the report; do not add numbers. Answer with JSON only: "
                                 '{"summary": "<text>"}', body, config)
        text = str((out or {}).get("summary", "")).strip()
        decision_word = "shadow" if "SHADOW" in state["steward"]["decision"] else "promot"
        if text and decision_word in text.lower() and len(text) < 800:
            summary = text
            lines.append(_note("Report writer", "LLM executive summary added"))
        else:
            lines.append(_note("Report writer", f"LLM summary rejected ({err or 'does not state the decision'}): "
                                                "template only"))
    full = body if not summary else body.replace("\n\n", f"\n\n**Summary:** {summary}\n\n", 1)
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text(full + "\n")
    return {"report": full, "trace": lines + [_note("Report writer", f"Report written: {REPORT.relative_to(AGENTIC)}")]}


def sign_off(state: LoopState, config: RunnableConfig) -> dict:
    """The model-risk owner approves or rejects the Model Steward's decision."""
    if not (config or {}).get("configurable", {}).get("hitl"):
        return {"sign_off": {"decision": "not asked (approval step off in this run)"}}
    answer = interrupt({"question": f"Model-risk owner: approve '{state['steward']['decision']}'?"})
    ok = str(answer).strip().lower() in {"approve", "a", "y", "yes", "true"}
    return {"sign_off": {"decision": "approved" if ok else "rejected"},
            "trace": [_note("Model-risk owner", "Approved" if ok else "Rejected: nothing changes")]}


def build(checkpointer=None):
    g = StateGraph(LoopState)
    for name, fn in [("outcome_collector", outcome_collector), ("calibrator", calibrator), ("red_team", red_team),
                     ("model_steward", model_steward), ("report", report), ("sign_off", sign_off)]:
        g.add_node(name, fn)
    g.add_edge(START, "outcome_collector")
    g.add_edge("outcome_collector", "calibrator")
    g.add_edge("calibrator", "red_team")
    g.add_edge("red_team", "model_steward")
    g.add_edge("model_steward", "report")
    g.add_edge("report", "sign_off")
    g.add_edge("sign_off", END)
    return g.compile(checkpointer=checkpointer, name="Learning Loop")


graph = build()


def main(argv: list[str] | None = None):
    import argparse
    import uuid

    from langgraph.checkpoint.memory import InMemorySaver
    from langgraph.types import Command
    from dotenv import load_dotenv
    load_dotenv(AGENTIC / ".env")
    ap = argparse.ArgumentParser(description="Run the learning loop once (offline agents).")
    ap.add_argument("--approve", action="store_true", help="ask for the model-risk owner's sign-off")
    args = ap.parse_args(argv)
    g = build(InMemorySaver()) if args.approve else graph
    cfg = {"configurable": {"thread_id": str(uuid.uuid4()), "hitl": args.approve},
           "run_name": "Shield learning loop", "tags": ["shield", "learning-loop"]}
    res = g.invoke({}, cfg)
    while "__interrupt__" in res:
        q = res["__interrupt__"][0].value["question"]
        res = g.invoke(Command(resume=input(f"\n{q} [approve/reject] ")), cfg)
    for t in res["trace"]:
        print(f"[{t['agent']}] {t['text']}")
    print(f"\nSign-off: {res['sign_off']['decision']}\nReport: {REPORT}")


if __name__ == "__main__":
    main()
