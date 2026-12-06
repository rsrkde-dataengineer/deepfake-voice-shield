"""Shield phase 1: a simple browser view of the IVR screening.

    cd agentic && .venv/bin/streamlit run ui/app.py
"""
from __future__ import annotations

import html
import sys
from pathlib import Path

import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import shield  # noqa: E402,F401  (repo on the path, .env loaded)
from shield import AGENTIC, ivr, llm, policy  # noqa: E402
from shield.graph import screen  # noqa: E402
from vshield import session  # noqa: E402

st.set_page_config(page_title="Shield IVR screening", page_icon="🛡️", layout="wide")
COLOR = {"PROCEED": "#1f9d55", "VERIFY": "#d97706", "ESCALATE": "#E0161E", "CONSENT": "#2563eb", "STANDARD": "#6b7280",
         "CHECKING": "#0e7490"}
AGENT = {"IVR API": "#0e7490", "Agent call API": "#0e7490", "Orchestrator": "#141414",
         "Synthetic Voice Agent": "#9333ea", "Similarity Agent": "#2563eb", "Recommendation Agent": "#15803d"}
PATH_CHOICES = {"Voice IVR: the caller answers in full (~15 s)": {},
                "Voice IVR: the caller says only 3 s": {"ivr_seconds": ivr.SHORT_ANSWER_SECONDS},
                "Keypad IVR: touch-tone only, no voice": {"ivr_type": "keypad"}}


@st.cache_data(show_spinner=False)
def calls() -> dict:
    return {c: session.load_call(c)["title"] for c in session.list_calls()}


@st.cache_data(show_spinner="Screening the call...")
def run(call_id: str, use_llm: bool, path: str) -> dict:
    return screen(call_id, **PATH_CHOICES[path], **({} if use_llm else {"llm": None}), tags=["ui"])


with st.sidebar:
    st.header("Shield phase 1")
    st.caption("Shield listens where it can hear the caller: in a voice IVR, otherwise in the first 15 s with the "
               "agent. Not sure in the IVR? It listens longer with the agent.")
    names = calls()
    call_id = st.selectbox("Demo call", list(names), format_func=lambda c: names[c])
    path = st.radio("How the caller meets the IVR", list(PATH_CHOICES))
    has_llm = llm.describe() != "none (rules fallback)"
    use_llm = st.toggle(f"LLM story: {llm.describe()}" if has_llm else "LLM: none set (template story)",
                        value=has_llm, disabled=not has_llm, help="Set SHIELD_LLM in agentic/.env")
    st.caption(f"Screened IVR options: {', '.join(map(str, sorted(ivr.SCREENED)))} · Similarity for clear AI voices: "
               f"{'always' if policy.ALWAYS_SIMILARITY else 'skipped'}")

s = run(call_id, use_llm, path)
d, rec = s["decision"], s["recommendation"]
st.title(s["ivr"]["title"])


def stage(title: str, body: str, color: str, active: bool) -> str:
    border = f"3px solid {color}" if active else "1px solid #d4d4d4"
    return (f"<div style='flex:1;border:{border};border-radius:12px;padding:10px 14px;opacity:{1 if active else .55}'>"
            f"<div style='font-size:12px;color:#6b7280;font-weight:700'>{title}</div>"
            f"<div style='font-size:14px;margin-top:4px'>{body}</div></div>")


checks = {c["where"]: c for c in s.get("checks", [])}


def check_text(where: str) -> str:
    c = checks.get(where)
    if c is None:
        return "No voice to check" if where == "ivr" else "Not needed: the IVR check was sure"
    found = policy.OUTCOMES[c["outcome"]][1]
    score = f" · spoof {c['spoof']:.0%}" if c["spoof"] is not None else ""
    score += f" · voiceprint {c['similarity']:.2f}" if c["similarity"] is not None else ""
    return f"{c['seconds']:.0f} s of speech{score}<br><b>{html.escape(found)}</b>"


ivr_color = COLOR[d["action"]] if d.get("where") == "ivr" else "#0e7490"
st.html("<div style='display:flex;gap:10px;align-items:stretch;margin-bottom:6px'>"
        + stage(f"1 · IVR CHECK · {s['ivr']['ivr_type'].upper()} IVR", check_text("ivr"),
                ivr_color, "ivr" in checks)
        + "<div style='align-self:center;font-size:22px'>→</div>"
        + stage("2 · AGENT CHECK · FIRST 15 S WITH THE CARE AGENT", check_text("agent"), COLOR[d["action"]],
                "agent" in checks)
        + "</div>")
if d.get("path"):
    st.caption(f"Path {d['path']}: {policy.PATHS[d['path']]}. {d.get('route', '')}")

c1, c2 = st.columns([2, 3])
with c1:
    st.html(f"<div style='background:{COLOR[d['action']]};color:#fff;border-radius:12px;padding:14px 18px'>"
            f"<div style='font-size:13px;opacity:.85'>SHIELD RECOMMENDATION</div>"
            f"<div style='font-size:30px;font-weight:800'>{d['action']}</div>"
            f"<div style='font-size:16px'>{html.escape(d['label'])}</div>"
            f"<div style='font-size:13px;margin-top:8px'>{html.escape(d['next_step'])}</div></div>")
    syn, sim = s.get("synthetic") or {}, s.get("similarity") or {}
    m1, m2 = st.columns(2)
    m1.metric("Spoof probability", f"{syn['spoof_probability']:.0%}" if syn else "-", help="Spectra-AASIST")
    m2.metric("Voiceprint match", f"{sim['voice_similarity']:.2f}" if sim.get("voice_similarity") is not None
              else "skipped", help="NVIDIA TitaNet cosine; 0.70 = match")
with c2:
    st.subheader("Agents at work")
    for t in s["trace"]:
        st.html(f"<div style='margin:4px 0;font-size:14px'><span style='background:{AGENT.get(t['agent'], '#444')};"
                f"color:#fff;border-radius:10px;padding:1px 8px;font-size:12px;font-weight:600;margin-right:8px'>"
                f"{t['agent']}</span>{html.escape(t['text'])}</div>")

tab_card, tab_token, tab_design = st.tabs(["Handoff card", "Trust token", "Design"])
with tab_card:
    st.info(f"**Story ({rec['story_source']}):** {rec['story']}")
    st.markdown(rec["card"])
with tab_token:
    st.json(rec["trust_token"])
with tab_design:
    p = AGENTIC / "docs" / "img" / "flow.png"
    if p.exists():
        st.image(str(p), caption="Phase 1 flow: where Shield listens")
    st.table([{"Path": k, "Meaning": v} for k, v in policy.PATHS.items()])
    st.table([{"Outcome": k, "Action": v[0], "Meaning": v[1], "Next step": v[2]} for k, v in policy.OUTCOMES.items()])
