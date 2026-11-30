"""Shield agent team: a simple browser view of the LangGraph agents working a call.

    cd agentic && .venv/bin/streamlit run ui/app.py
"""
from __future__ import annotations

import html
import json
import sys
from pathlib import Path

import plotly.graph_objects as go
import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import shield_agents  # noqa: E402,F401  (repo on the path, .env loaded)
from shield_agents import AGENTIC, llm, registry  # noqa: E402
from shield_agents.graph import run_call  # noqa: E402
from vshield import session  # noqa: E402

st.set_page_config(page_title="Shield agent team", page_icon="🛡️", layout="wide")
ACTION_COLOR = {"PROCEED": "#1f9d55", "STEP_UP": "#d97706", "ESCALATE": "#E0161E", "AUTHORIZED_AGENT": "#2563eb"}
AGENT_COLOR = {"Gatekeeper": "#0e7490", "Voice Forensics": "#9333ea", "Conversation Analyst": "#2563eb",
               "Verifier": "#b45309", "Concierge": "#15803d", "Risk Arbiter": "#E0161E", "Call Guardian": "#141414",
               "Scribe": "#15803d", "Care agent": "#15803d", "Shield": "#6b7280"}

st.html("""<style>
.badge{display:inline-block;padding:1px 8px;border-radius:10px;color:#fff;font-size:12px;font-weight:600;margin-right:6px}
.line{margin:2px 0 2px 18px;font-size:14px}.say{margin:10px 0 2px 0;font-size:15px}
.who{font-weight:700;color:#6b7280;margin-right:6px}.off{opacity:.55}.alert{color:#b91c1c}
.card{border-radius:12px;padding:14px 18px;color:#fff}
</style>""")


@st.cache_data(show_spinner=False)
def calls() -> dict:
    return {c: session.load_call(c)["title"] for c in session.list_calls()}


@st.cache_data(show_spinner="The agents are working the call...")
def run(call_id: str, off: tuple, use_llm: bool) -> dict:
    return run_call(call_id, disabled=list(off), **({} if use_llm else {"llm": None}))


with st.sidebar:
    st.header("Shield agent team")
    st.caption(registry.PRINCIPLE)
    names = calls()
    call_id = st.selectbox("Call", list(names), format_func=lambda c: names[c])
    off_names = st.multiselect("Switch agents off (what breaks?)",
                               [a["name"] for a in registry.AGENTS if a["key"] != "risk_arbiter"])
    has_llm = llm.describe() != "none (rules fallback)"
    use_llm = st.toggle(f"Use the LLM: {llm.describe()}" if has_llm else "LLM: none set (rules only)",
                        value=has_llm, disabled=not has_llm,
                        help="Set SHIELD_LLM in agentic/.env. Without it every agent runs on rules.")
    st.caption("Replays a recorded call turn by turn through the LangGraph agents. With LangSmith keys in "
               "agentic/.env every run is traced.")

state = run(call_id, tuple(next(a["key"] for a in registry.AGENTS if a["name"] == n) for n in off_names), use_llm)
call, hist, final = state["call"], state["history"], state["history"][-1]

st.title(call["title"])
st.caption(call["summary"])
color = ACTION_COLOR.get(final["action"], "#444")
token = (state.get("handoff") or {}).get("trust_token") or {}
c1, c2 = st.columns([2, 3])
with c1:
    st.html(f"<div class='card' style='background:{color}'><div style='font-size:13px;opacity:.85'>SHIELD DECISION</div>"
            f"<div style='font-size:30px;font-weight:800'>{final['action'].replace('_', ' ')} · {final['risk']:.0f}%</div>"
            f"<div style='font-size:16px'>{html.escape(final['verdict'])}</div>"
            f"<div style='font-size:13px;margin-top:6px'>Trust token: "
            f"{'VERIFIED - no re-verification on transfer' if token.get('verified') else 'not verified'}</div></div>")
    for r in final["reasons"]:
        st.markdown(f"- {r}")
with c2:
    fig = go.Figure()
    for lo, hi, c in ((0, 40, "rgba(31,157,85,.08)"), (40, 80, "rgba(217,119,6,.10)"), (80, 100, "rgba(224,22,30,.10)")):
        fig.add_hrect(y0=lo, y1=hi, fillcolor=c, line_width=0)
    fig.add_trace(go.Scatter(x=[h["turn_idx"] for h in hist], y=[h["risk"] for h in hist], mode="lines+markers",
                             line=dict(color="#141414", width=2), marker=dict(size=7),
                             hovertext=[f"{h['action']} · {h['verdict']}" for h in hist], name="Risk"))
    fig.update_layout(height=260, margin=dict(l=10, r=10, t=30, b=10), title="Fraud risk by turn (-1 = before answer)",
                      yaxis=dict(range=[0, 100], title="%"), xaxis=dict(title="turn"), showlegend=False)
    st.plotly_chart(fig, use_container_width=True)

tab_trace, tab_card, tab_eval, tab_how = st.tabs(["Agents at work", "Handoff", "What each agent is worth",
                                                  "How it works"])

with tab_trace:
    for t in state["trace"]:
        who, kind, text = t["agent"], t["kind"], html.escape(t["text"])
        if kind == "transcript":
            ev = f" <i>({t['event'].replace('_', ' ')} on the customer's phone)</i>" if t.get("event") else ""
            st.html(f"<div class='say'><span class='who'>{who}</span><i>{text}</i>{ev}</div>")
            continue
        cls = "off" if kind == "off" else "alert" if kind == "alert" else ""
        mark = {"llm": " <span class='badge' style='background:#0891b2'>LLM</span>"}.get(kind, "")
        st.html(f"<div class='line {cls}'><span class='badge' style='background:{AGENT_COLOR.get(who, '#444')}'>"
                f"{who}</span>{mark}{text}</div>")

with tab_card:
    h = state.get("handoff") or {}
    if h.get("summary"):
        st.info(f"**Summary ({h.get('summary_source')}):** {h['summary']}")
    st.markdown(h.get("card") or "_Scribe switched off: no handoff card, the receiving agent re-verifies._")
    if h.get("referral"):
        with st.expander("Fraud referral"):
            st.markdown(h["referral"])
    with st.expander("Trust token (attached to the transfer)"):
        st.json(token)

with tab_eval:
    st.markdown("Each agent switched off in turn, all seven calls replayed (a check counts only if Shield asked for "
                "it; no answers invented). `python -m shield_agents.ablation`")
    path = AGENTIC / "reports" / "ablation.json"
    if path.exists():
        res = json.loads(path.read_text())
        order = {"wrong": 0, "degraded": 1, "correct": 2}
        rows = []
        for k, s in res["summary"].items():
            worst = sorted((r for r in res["rows"] if r["agent"] == k and r["effect"]), key=lambda r: order[r["grade"]])
            rows.append({"Agent off": registry.by_key(k)["name"], "Wrong": s["wrong"], "Degraded": s["degraded"],
                         "Most serious consequence": f"{worst[0]['call']}: {worst[0]['effect']}" if worst else ""})
        st.table(rows)
    else:
        st.warning("Run `python -m shield_agents.ablation` first.")

with tab_how:
    st.markdown(f"**{registry.PRINCIPLE}**")
    for img, cap in (("hld.png", "High-level design"), ("lld.png", "The agent graph (LangGraph)")):
        p = AGENTIC / "docs" / "img" / img
        if p.exists():
            st.image(str(p), caption=cap)
    st.dataframe([{"Agent": a["name"], "Kind": a["kind"], "Job": a["goal"], "Tools": ", ".join(a["tools"]),
                   "LLM": a["llm"]} for a in registry.AGENTS], use_container_width=True, hide_index=True)
