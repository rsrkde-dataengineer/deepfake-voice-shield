"""Generate agentic/docs/Shield_agentic_architecture.drawio (5 pages) from the agent registry and DESIGN.md.

Plain Python (stdlib only). Agent names, tools and the autonomy ladder come from shield_agents/registry.py, the call
state and guardrails from DESIGN.md, the data contracts from vshield/models.py, so the diagram cannot drift from the code.

    python agentic/docs/build/drawio_gen.py
"""
from __future__ import annotations

import ast
import html
import re
import sys
from pathlib import Path

DOCS = Path(__file__).resolve().parents[1]
AGENTIC = DOCS.parent
REPO = AGENTIC.parent
sys.path.insert(0, str(AGENTIC))
from shield_agents import registry  # noqa: E402

OUT = DOCS / "Shield_agentic_architecture.drawio"
AG = {a["key"]: a for a in registry.all_agents()}
NAME = {k: a["name"] for k, a in AG.items()}

# ---- palette (one meaning per colour, same on every page) -------------------------------------------------------
INK, RED = "#141414", "#E0161E"
CAT = {   # key: (fill, stroke, font, extra style, legend label)
    "rules": ("#EAF1FB", "#3B6BB0", INK, "", "Deterministic agent / rules"),
    "ml": ("#E6F4EA", "#2E7D32", INK, "", "ML model (measured, no LLM)"),
    "llm": ("#F3EAFB", "#7B3FB5", INK, "dashed=1;", "LLM optional (rules fallback)"),
    "arbiter": (INK, INK, "#FFFFFF", "", "Risk Arbiter: rules engine, NOT an LLM"),
    "human": ("#FFF3E0", "#E08A00", INK, "", "Person (approves / signs off)"),
    "gcp": ("#E8F0FE", "#1A73E8", INK, "", "Google Cloud managed service"),
    "ext": ("#F4F4F4", "#8C8C8C", INK, "", "Existing / external system"),
    "threat": ("#FDECEC", RED, INK, "", "Fraudulent caller"),
    "learn": ("#E0F2F1", "#00796B", INK, "", "Learning loop (offline agent)"),
    "work": ("#FFFFFF", "#5F6368", INK, "", "Workload on GKE"),
}
FONT = "fontFamily=Helvetica;"


def style(cat: str, size: int = 12, extra: str = "", rounded: bool = True) -> str:
    fill, stroke, font, ex, _ = CAT[cat]
    r = "rounded=1;arcSize=10;" if rounded else "rounded=0;"
    return (f"{r}whiteSpace=wrap;html=1;{FONT}fontSize={size};fillColor={fill};strokeColor={stroke};"
            f"fontColor={font};strokeWidth=1.5;spacing=6;{ex}{extra}")


def group_style(stroke="#9E9E9E", fill="#FAFAFA", dashed=True, size=13, width=1.5, font=INK) -> str:
    return (f"rounded=1;arcSize=3;whiteSpace=wrap;html=1;{FONT}fillColor={fill};strokeColor={stroke};"
            f"strokeWidth={width};{'dashed=1;dashPattern=6 4;' if dashed else ''}verticalAlign=top;align=left;"
            f"spacingLeft=10;spacingTop=4;fontSize={size};fontStyle=1;fontColor={font};")


TEXT = f"text;html=1;{FONT}whiteSpace=wrap;strokeColor=none;fillColor=none;"
EDGE = (f"edgeStyle=orthogonalEdgeStyle;rounded=1;orthogonalLoop=1;html=1;{FONT}endArrow=blockThin;endFill=1;"
        "strokeColor=#555555;strokeWidth=1.5;fontSize=11;fontColor=#333333;labelBackgroundColor=#FFFFFF;"
        "jumpStyle=arc;jumpSize=10;")
DASHED = EDGE + "dashed=1;"
STRAIGHT = EDGE.replace("edgeStyle=orthogonalEdgeStyle;", "")


def gcp_icon(name: str) -> str:
    return (f"sketch=0;html=1;{FONT}fillColor=#5184F3;strokeColor=none;shape=mxgraph.gcp2.hexIcon;prIcon={name};"
            "labelPosition=right;verticalLabelPosition=middle;align=left;verticalAlign=middle;spacingLeft=6;"
            "fontSize=12;fontColor=#141414;")


def gcp_icon_below(name: str) -> str:
    return gcp_icon(name).replace("labelPosition=right;verticalLabelPosition=middle;align=left;verticalAlign=middle;"
                                  "spacingLeft=6;", "labelPosition=center;verticalLabelPosition=bottom;align=center;"
                                                    "verticalAlign=top;spacingTop=2;")


def k8s_icon(name: str) -> str:
    return (f"sketch=0;html=1;{FONT}dashed=0;fillColor=#2875E2;strokeColor=#ffffff;points=[];"
            f"shape=mxgraph.kubernetes.icon;prIcon={name};labelPosition=right;verticalLabelPosition=middle;"
            "align=left;verticalAlign=middle;spacingLeft=4;fontSize=11;fontColor=#141414;")


def esc(s: str) -> str:
    return html.escape(s, quote=True)


def small(s: str, color: str = "#555555", size: int = 10) -> str:
    return f'<font style="font-size:{size}px" color="{color}">{s}</font>'


LLM_TAG = small("&#9670; LLM optional", "#7B3FB5", 10)


class Page:
    def __init__(self, pid: str, name: str, w: int, h: int):
        self.pid, self.name, self.w, self.h = pid, name, w, h
        self.cells: list[str] = []
        self.n = 0
        self.geo: dict[str, tuple] = {}

    def _id(self, key: str | None) -> str:
        self.n += 1
        return f"{self.pid}-{key or self.n}"

    def box(self, label, x, y, w, h, st, key=None) -> str:
        cid = self._id(key)
        self.geo[cid] = (x, y, w, h)
        self.cells.append(f'<mxCell id="{cid}" value="{esc(label)}" style="{st}" vertex="1" parent="1">'
                          f'<mxGeometry x="{x}" y="{y}" width="{w}" height="{h}" as="geometry"/></mxCell>')
        return cid

    def text(self, label, x, y, w, h, size=12, align="left", valign="middle", color=INK, bold=False, extra=""):
        st = (f"{TEXT}fontSize={size};align={align};verticalAlign={valign};fontColor={color};"
              f"{'fontStyle=1;' if bold else ''}{extra}")
        return self.box(label, x, y, w, h, st)

    def edge(self, s, t, label="", st=EDGE, pts=None, exit=None, entry=None, lpos=0.0, loff=(0, 0)) -> str:
        cid = self._id(None)
        if exit:
            st += f"exitX={exit[0]};exitY={exit[1]};exitDx=0;exitDy=0;"
        if entry:
            st += f"entryX={entry[0]};entryY={entry[1]};entryDx=0;entryDy=0;"
        inner = ""
        if pts:
            inner += '<Array as="points">' + "".join(f'<mxPoint x="{x}" y="{y}"/>' for x, y in pts) + "</Array>"
        if loff != (0, 0):
            inner += f'<mxPoint x="{loff[0]}" y="{loff[1]}" as="offset"/>'
        self.cells.append(f'<mxCell id="{cid}" value="{esc(label)}" style="{st}" edge="1" parent="1" source="{s}" '
                          f'target="{t}"><mxGeometry x="{lpos}" relative="1" as="geometry">{inner}</mxGeometry></mxCell>')
        return cid

    def line(self, p1, p2, label="", st=STRAIGHT, pts=None, lpos=0.0, loff=(0, 0)) -> str:
        """A free edge between two points (sequence-diagram messages, lifelines)."""
        cid = self._id(None)
        inner = (f'<mxPoint x="{p1[0]}" y="{p1[1]}" as="sourcePoint"/>'
                 f'<mxPoint x="{p2[0]}" y="{p2[1]}" as="targetPoint"/>')
        if pts:
            inner += '<Array as="points">' + "".join(f'<mxPoint x="{x}" y="{y}"/>' for x, y in pts) + "</Array>"
        if loff != (0, 0):
            inner += f'<mxPoint x="{loff[0]}" y="{loff[1]}" as="offset"/>'
        self.cells.append(f'<mxCell id="{cid}" value="{esc(label)}" style="{st}" edge="1" parent="1">'
                          f'<mxGeometry x="{lpos}" relative="1" as="geometry">{inner}</mxGeometry></mxCell>')
        return cid

    def banner(self, title: str, subtitle: str = ""):
        self.text(f"<b>{title}</b>", 30, 18, self.w - 60, 34, size=24)
        if subtitle:
            self.text(subtitle, 30, 52, self.w - 60, 22, size=13, color="#555555")

    def principle(self, y: int):
        p = registry.PRINCIPLE.replace("People approve.", f'<font color="#FF5A5F">People approve.</font>')
        self.box(f"<b>{p}</b>", 30, y, self.w - 60, 34,
                 f"rounded=1;arcSize=20;html=1;{FONT}fillColor={INK};strokeColor=none;fontColor=#FFFFFF;fontSize=16;")

    def legend(self, x, y, cats, cols=None, title="Legend", extra_edges=True):
        cols = cols or len(cats)
        cw = 270
        rows = (len(cats) + cols - 1) // cols + (1 if extra_edges else 0)
        h = 34 + rows * 28
        self.box("", x, y, cols * cw + 20, h, group_style(stroke="#C8C8C8", fill="#FFFFFF", dashed=False, size=12))
        self.text(f"<b>{title}</b>", x + 10, y + 4, 200, 22, size=12)
        for i, c in enumerate(cats):
            r, k = divmod(i, cols)
            fill, stroke, font, ex, label = CAT[c]
            self.box("", x + 12 + k * cw, y + 34 + r * 28, 30, 18, style(c, 10))
            self.text(label, x + 48 + k * cw, y + 32 + r * 28, cw - 50, 22, size=11)
        if extra_edges:
            r = (len(cats) + cols - 1) // cols
            yy = y + 34 + r * 28 + 9
            self.line((x + 12, yy), (x + 52, yy))
            self.text("data / control flow", x + 58, yy - 11, 150, 22, size=11)
            self.line((x + 12 + cw, yy), (x + 52 + cw, yy), st=STRAIGHT + "dashed=1;")
            self.text("feedback / optional", x + 58 + cw, yy - 11, 180, 22, size=11)

    def xml(self) -> str:
        cells = '<mxCell id="0"/><mxCell id="1" parent="0"/>' + "".join(self.cells)
        return (f'<diagram id="{self.pid}" name="{esc(self.name)}"><mxGraphModel dx="1400" dy="900" grid="1" '
                f'gridSize="10" guides="1" tooltips="1" connect="1" arrows="1" fold="1" page="1" pageScale="1" '
                f'pageWidth="{self.w}" pageHeight="{self.h}" background="#FFFFFF" math="0" shadow="0"><root>{cells}'
                f"</root></mxGraphModel></diagram>")


# ---- sources ------------------------------------------------------------------------------------------------------
def design_table(heading: str) -> list[list[str]]:
    """Rows (without the header) of the first markdown table after the heading that starts with `heading`."""
    lines = (AGENTIC / "DESIGN.md").read_text().splitlines()
    start = next(i for i, ln in enumerate(lines) if ln.lstrip("#").strip().startswith(heading))
    rows = []
    for ln in lines[start + 1:]:
        if ln.startswith("|"):
            rows.append([c.strip().replace("`", "").replace("**", "") for c in ln.strip().strip("|").split("|")])
        elif rows:
            break
    return [r for r in rows if not set("".join(r)) <= set("-: ")][1:]


def dataclass_fields() -> dict[str, list[str]]:
    tree = ast.parse((REPO / "vshield" / "models.py").read_text())
    return {n.name: [s.target.id for s in n.body if isinstance(s, ast.AnnAssign)]
            for n in tree.body if isinstance(n, ast.ClassDef)}


def tools(key: str) -> str:
    return ", ".join(AG[key]["tools"])


# ---- page 1: HLD ----------------------------------------------------------------------------------------------------
def page_hld() -> Page:
    p = Page("hld", "1 HLD", 1760, 1200)
    p.banner("Deepfake Voice Shield: agentic architecture (high level)",
             "A team of specialist agents guards every Customer Care call from the IVR to the handoff, acts with a "
             "person's approval, and learns after every call.")
    p.principle(84)
    C = {0: (50, 220), 1: (320, 180), 2: (550, 180), 3: (780, 220), 4: (1050, 180), 5: (1280, 180), 6: (1510, 200)}

    # call path (existing systems)
    p.box("Call path: systems we already have", 30, 128, 1700, 178, group_style(size=13))
    callers_g = p.box("Who calls", 48, 158, 236, 140,
                      group_style(stroke="#BDBDBD", fill="#FFFFFF", dashed=False, size=11))
    callers = [("Genuine customer", "ext"), ("Voice clone of the customer", "threat"), ("Human impersonator", "threat"),
               ("AI negotiation bot", "threat"), ("Customer's AI assistant (disclosed)", "ext")]
    for i, (c, cat) in enumerate(callers):
        p.box(c, 58, 184 + i * 21, 216, 19, style(cat, 11, "spacing=1;"))
    sbc = p.box("<b>Carrier network + SBC</b><br>" + small("caller ID, STIR/SHAKEN", size=11), C[1][0], 193, C[1][1], 70,
                style("ext"))
    ivr = p.box("<b>IVR</b><br>" + small("intent, keypress timing", size=11), C[2][0], 193, C[2][1], 70, style("ext"))
    ccp = p.box("<b>Contact-centre platform</b><br>" + small("routing, CTI, transfers", size=11), C[3][0], 193, C[3][1],
                70, style("ext"))
    desk = p.box("<b>Care agent desktop</b><br>" + small("Shield panel: risk, hint, card", size=11), C[5][0], 193,
                 C[5][1], 70, style("ext"))
    agent = p.box("<b>Care agent</b><br>" + small("asks the suggested check; approves holds, owner pushes, fraud "
                                                   "transfers", size=11), C[6][0], 178, C[6][1], 100, style("human"))
    p.edge(callers_g, sbc)
    p.edge(sbc, ivr)
    p.edge(ivr, ccp)
    p.edge(ccp, desk)
    p.edge(desk, agent, st=EDGE + "startArrow=blockThin;startFill=1;")

    # Shield platform
    p.box("", 30, 322, 1700, 560, group_style(stroke=RED, fill="#FFFFFF", dashed=False, size=15, width=2))
    p.text("<b>Deepfake Voice Shield</b><br>" + small("agent platform on Google Cloud (GKE)", INK, 13), 44, 328, 250, 44,
           size=17, valign="top")
    p.box("Platform services used by the agents", 48, 380, 236, 292,
          group_style(stroke="#BDBDBD", fill="#FAFAFA", size=11))
    svc = [("<b>Voice models on GPU</b><br>" + small("NVIDIA Triton: TitaNet-Large, Spectra-AASIST"), "ml"),
           ("<b>Call state + checkpoints</b><br>" + small("Memorystore for Redis"), "gcp"),
           ("<b>Decisions, consent, voiceprints</b><br>" + small("AlloyDB (CMEK, Cloud HSM)"), "gcp"),
           ("<b>Optional approved LLM</b><br>" + small("NVIDIA NIM or Vertex AI; never sets risk"), "llm")]
    for i, (lbl, cat) in enumerate(svc):
        p.box(lbl, 58, 408 + i * 64, 216, 56, style(cat, 12))
    fork = p.box("<b>Audio fork</b> (SIPREC)<br>" + small("media gateway + VAD"), C[1][0], 372, C[1][1], 56, style("work"))
    asr = p.box("<b>Streaming ASR</b><br>" + small("NVIDIA Riva, Parakeet"), C[1][0], 454, C[1][1], 56, style("ml"))
    ev = p.box("<b>Turn events</b><br>" + small("Pub/Sub"), C[1][0], 536, C[1][1], 52, style("gcp"))
    p.edge(sbc, fork, "forked copy<br>of the audio", lpos=-0.45)
    p.edge(fork, asr)
    p.edge(asr, ev)
    gk = p.box(f"<b>{NAME['gatekeeper']}</b><br>" + small("before answer: caller line, account risk, high-risk "
                                                          "request &#8594; starting risk, routing"),
               C[2][0], 372, C[2][1], 96, style("rules"))
    p.edge(ivr, gk, "intent,<br>keypresses", exit=(0.3, 1), entry=(0.3, 0), lpos=-0.45)
    grp = p.box("Every caller turn, in parallel", 770, 372, 240, 292,
          group_style(stroke="#3B6BB0", fill="#F7FAFE", size=11))
    spec = [("voice_forensics", "synthetic? the holder's voice?", "ml", ""),
            ("conversation_analyst", "timing, script, pressure, AI disclosure", "rules", LLM_TAG),
            ("verifier", "liveness phrase, account question, owner's tap", "rules", ""),
            ("concierge", "AI assistant: consent and scope", "rules", "")]
    sp = {}
    for i, (k, d, cat, tag) in enumerate(spec):
        sp[k] = p.box(f"<b>{NAME[k]}</b><br>" + small(d) + ("<br>" + tag if tag else ""), 782, 400 + i * 64, 216, 56,
                      style(cat))
    p.edge(ev, grp, "turns +<br>timestamps", exit=(1, 0.5), entry=(0, 0.637), lpos=0.5)
    arb = p.box(f"<b>{NAME['risk_arbiter']}</b><br>" + small("rules engine, not an LLM<br>risk %, verdict, allowed "
                                                            "actions; veto", "#DDDDDD"),
                C[4][0], 440, C[4][1], 96, style("arbiter"))
    sup = p.box(f"<b>{NAME['supervisor']}</b><br>" + small("next best action, one-line hint") + "<br>" + LLM_TAG,
                C[5][0], 440, C[5][1], 96, style("rules"))
    scr = p.box(f"<b>{NAME['scribe']}</b><br>" + small("handoff card, trust token, fraud referral") + "<br>" + LLM_TAG,
                C[6][0], 440, C[6][1], 96, style("rules"))
    p.edge(gk, arb, "pre-answer: starting risk", exit=(0.8, 0), entry=(0.5, 0), pts=[(694, 350), (1140, 350)])
    p.edge(grp, arb, exit=(1, 0.4), entry=(0, 0.5))
    p.edge(arb, sup)
    p.edge(sup, scr)
    p.edge(sup, desk, "risk %, verdict,<br>next best action<br>(&#8804; 1 s)", exit=(0.5, 0), entry=(0.5, 1))
    p.edge(scr, agent, "handoff card +<br>trust token (CTI<br>attached data)", exit=(0.5, 0), entry=(0.5, 1))

    p.box("<b>Fail-safe:</b> Shield listens to a forked copy of the audio and is never in the call path. If any part "
          "is down, the agent's screen says so and the call proceeds with today's standard verification. Shield never "
          "hangs up, refuses service or changes an account.", 48, 700, 560, 74,
          style("ext", 12, f"strokeColor={RED};fillColor=#FFF7F7;align=left;spacingLeft=10;"))
    # learning loop
    loop_box = p.box("Learning loop: after the call", 770, 690, 625, 178, group_style(stroke="#00796B", fill="#F4FBFA", size=11))
    oc = p.box(f"<b>{NAME['outcome_collector']}</b>", 788, 722, 172, 50, style("learn"))
    cal = p.box(f"<b>{NAME['calibrator']}</b>", 788, 802, 172, 50, style("learn"))
    rt = p.box(f"<b>{NAME['red_team']}</b>", 1009, 802, 172, 50, style("learn"))
    ms = p.box(f"<b>{NAME['model_steward']}</b>", 1009, 722, 172, 50, style("learn"))
    owner = p.box("<b>Model-risk owner</b><br>" + small("signs off"), 1256, 717, 126, 60, style("human", 11))
    p.edge(oc, cal)
    p.edge(cal, rt)
    p.edge(rt, ms)
    p.edge(ms, owner, "sign-off")
    p.edge(ms, arb, "signed-off thresholds,<br>models, bad numbers", st=DASHED, exit=(0.5, 0), entry=(0.25, 1))

    # enterprise systems
    p.box("Enterprise systems (sources of truth)", 30, 900, 1700, 132, group_style(size=13))
    ent1 = p.box("<b>Caller-ID reputation</b> (ANI, STIR/SHAKEN) &#183; <b>Account risk store</b> &#183; "
                 "<b>Billing</b>", 320, 932, 410, 62, style("ext"))
    bq = p.box("<b>Outcomes</b> (BigQuery) &#183; <b>Looker</b> chip_cs Handoffs baseline", 782, 932, 453, 62,
               style("gcp"))
    app = p.box("<b>Customer app push</b><br>" + small("'Is this you?', consent"), 1280, 932, 180, 62, style("ext"))
    fraud = p.box("<b>Fraud case system</b>", 1510, 932, 200, 62, style("ext"))
    p.edge(gk, ent1, "lookups", exit=(0.5, 1), entry=(0.778, 0))
    p.edge(bq, loop_box, "outcomes in,<br>KPIs out", st=EDGE + "startArrow=blockThin;startFill=1;",
           exit=(0.2, 0), entry=(0.2, 1))
    p.edge(sup, app, "owner confirmation,<br>consent", exit=(0.75, 1), entry=(0.75, 0), lpos=-0.62)
    p.edge(scr, fraud, "fraud<br>referral", exit=(0.5, 1), entry=(0.5, 0), lpos=-0.62)
    p.edge(fraud, bq, "case outcomes", exit=(0.2, 1), entry=(0.5, 1), pts=[(1550, 1016), (1008, 1016)])
    fa = p.box("<b>Fraud analyst</b><br>" + small("owns referrals, confirms cases"), 1510, 1052, 200, 56, style("human"))
    p.edge(fraud, fa, exit=(0.7, 1), entry=(0.7, 0))
    p.legend(30, 1052, ["rules", "ml", "llm", "arbiter", "human", "gcp", "ext", "threat", "learn"], cols=5)
    return p


# ---- page 2: LLD, the LangGraph agent graph --------------------------------------------------------------------------
def page_lld() -> Page:
    p = Page("lld", "2 LLD - agent graph", 1760, 1180)
    p.banner("Low-level design: the LangGraph agent graph",
             "As built in agentic/shield_agents/graph.py (LangGraph StateGraph + LangChain tools; the branch after the "
             "supervisor is the conditional edge after_supervisor). Each agent wraps the verified vshield engine.")
    X, W = 480, 240

    def node(key, title, lines, y, h, cat, x=X, w=W):
        body = "<br>".join(small(l, "#DDDDDD" if cat == "arbiter" else "#555555") for l in lines)
        return p.box(f"<b>{key}</b>" + (f" &#183; {title}" if title else "") + "<br>" + body, x, y, w, h, style(cat, 12))

    start = p.box("START", 560, 96, 80, 34, f"ellipse;whiteSpace=wrap;html=1;{FONT}fillColor={INK};strokeColor=none;"
                  "fontColor=#FFFFFF;fontSize=11;fontStyle=1;")
    load = node("load", "", ["call + fictional account (data/)", "stored model scores per caller turn"], 156, 56, "work")
    gk = node("gatekeeper", NAME["gatekeeper"], [f"tools: {tools('gatekeeper')}", "wraps vshield/signals/context.py"],
              240, 76, "rules")
    listen = node("listen", "", ["next turn: scripted (prototype)", "streaming ASR turn (production)"], 348, 56, "work")
    fx, fw = [70, 340, 610, 880], 250
    spec = [("voice_forensics", "ml", [f"tool: {tools('voice_forensics')}", "wraps detectors.py,",
                                        "signals/synthetic_voice.py, voiceprint.py"]),
            ("conversation_analyst", "rules", [f"tool: {tools('conversation_analyst')}", "wraps signals/behavior.py",
                                               "&#9670; LLM cues: must quote transcript"]),
            ("verifier", "rules", [f"tool: {tools('verifier')}", "wraps challenge.py, identity.py",
                                   "liveness, account question, owner's tap"]),
            ("concierge", "rules", [f"tool: {tools('concierge')}", "consent + scope",
                                    "AUTHORIZED_AGENT path in fusion.py"])]
    sp = [node(k, NAME[k], lines, 438, 104, cat, x=fx[i], w=fw) for i, (k, cat, lines) in enumerate(spec)]
    arb = node("risk_arbiter", NAME["risk_arbiter"], [f"tool: {tools('risk_arbiter')}, wraps fusion.py",
                                                  "deterministic, no LLM; veto"], 584, 72, "arbiter")
    sup = node("supervisor", NAME["supervisor"], [f"tools: {tools('supervisor')}",
                                                   "&#9670; LLM: action must be on the allowed list,",
                                                   "else the policy default"], 690, 90, "rules")
    dia = p.box("more<br>turns?", 545, 808, 110, 64, f"rhombus;whiteSpace=wrap;html=1;{FONT}fillColor=#FFFFFF;"
                "strokeColor=#555555;strokeWidth=1.5;fontSize=12;fontStyle=1;")
    hr = node("human_review", "", ["interrupt() only if the final action is", "ESCALATE and HITL is on;",
                                   "records approve / override"], 904, 72, "human")
    scr = node("scribe", NAME["scribe"], [f"tools: {tools('scribe')}", "wraps handoff.py; &#9670; LLM summary must",
                                          "state the same risk % and action"], 1004, 84, "rules")
    end = p.box("END", 560, 1116, 80, 34, f"ellipse;whiteSpace=wrap;html=1;{FONT}fillColor={INK};strokeColor=none;"
                "fontColor=#FFFFFF;fontSize=11;fontStyle=1;")
    p.edge(start, load)
    p.edge(load, gk)
    p.edge(gk, arb, "pre-answer:<br>starting risk", exit=(1, 0.5), entry=(1, 0.5), pts=[(1160, 278), (1160, 620)],
           lpos=-0.45)
    for i, s_ in enumerate(sp):
        p.edge(listen, s_, "fan-out (parallel)" if i == 0 else "", exit=(0.5, 1), entry=(0.5, 0), lpos=0.35)
        p.edge(s_, arb, "fan-in" if i == 3 else "", exit=(0.5, 1), entry=(0.2 + 0.2 * i, 0))
    p.edge(arb, sup)
    p.edge(sup, dia)
    p.edge(dia, listen, "yes: next turn", exit=(0, 0.5), entry=(0, 0.5), pts=[(40, 840), (40, 376)], lpos=-0.62)
    p.edge(dia, hr, "no: call ended")
    p.edge(hr, scr)
    p.edge(scr, end)
    ca = p.box("<b>Care agent</b><br>" + small("approves or overrides"), 790, 909, 190, 62, style("human"))
    p.edge(hr, ca, "interrupt /<br>resume", st=EDGE + "startArrow=blockThin;startFill=1;")
    p.box("<b>&#9670; Where an LLM is used, and its guardrails</b><br>"
          "&#8226; Conversation Analyst: a cue must quote the transcript verbatim or it is dropped; cues are advisory, "
          "never scored<br>"
          "&#8226; Supervisor: the chosen action must be on the Arbiter's allowed list, otherwise the policy default<br>"
          "&#8226; Scribe: the summary must state the same risk % and action, otherwise the template card<br>"
          "&#8226; Any LLM error or timeout: rules fallback. Shield runs with no LLM at all<br>"
          "&#8226; The Risk Arbiter never uses an LLM", 760, 690, 380, 160,
          style("llm", 11, "align=left;verticalAlign=top;spacingLeft=10;spacingTop=8;"))
    p.box("<b>Production:</b> the same graph runs as a GKE service; the state is keyed by call ID and checkpointed in "
          "Memorystore (Redis), so a transfer continues the same state. LangSmith traces every node and tool call.",
          70, 904, 380, 96, style("gcp", 11, "align=left;spacingLeft=10;"))

    # side panel: shared state + data contracts
    rows = design_table("4. Shared call state")
    trs = "".join(f'<tr><td style="padding:2px 6px;border-top:1px solid #DDD"><b>{esc(a)}</b></td>'
                  f'<td style="padding:2px 6px;border-top:1px solid #DDD">{esc(b)}</td>'
                  f'<td style="padding:2px 6px;border-top:1px solid #DDD">{esc(c)}</td></tr>' for a, b, c in rows)
    table = ('<div style="text-align:left"><b style="font-size:13px">Shared call state (LangGraph CallState)</b>'
             '<table style="font-size:10px;border-collapse:collapse;margin-top:6px;width:100%">'
             '<tr style="color:#555"><td style="padding:2px 6px">Field</td><td style="padding:2px 6px">Written by</td>'
             f'<td style="padding:2px 6px">Meaning</td></tr>{trs}</table></div>')
    p.box(table, 1200, 96, 530, 296, style("ext", 11, "fillColor=#FFFFFF;align=left;verticalAlign=top;spacing=10;arcSize=3;"))
    fields = dataclass_fields()
    notes = {"score": "0 genuine ... 1 fraud", "risk": "1-99 %", "action": "PROCEED / STEP_UP / ESCALATE / "
             "AUTHORIZED_AGENT", "weight": "trust now (0-1.5)", "pattern": "clone / bot / other_voice"}
    p.text("<b>Data contracts</b> " + small("(vshield/models.py, parsed when this file is generated)", size=11),
           1200, 446, 530, 24, size=13)
    for (cls, x, y, w), in [[("Turn", 1200, 478, 255)], [("SignalResult", 1475, 478, 255)],
                            [("Decision", 1475, 650, 255)]]:
        lines = "<br>".join(f"{f}" + (small(f"  {notes[f]}", "#777777") if f in notes else "")
                            for f in fields.get(cls, []))
        h = 34 + 15 * len(fields.get(cls, [])) + (18 if cls == "Decision" else 0)
        p.box(f'<div style="text-align:left"><b>{cls}</b><hr style="margin:3px 0">'
              f'<span style="font-size:11px">{lines}</span></div>', x, y, w, h,
              style("work", 11, "align=left;verticalAlign=top;spacing=8;arcSize=4;"))
    p.legend(1200, 880, ["rules", "ml", "llm", "arbiter", "human", "gcp"], cols=2, extra_edges=True)
    return p


# ---- page 3: runtime system design + sequence -----------------------------------------------------------------------
def page_runtime() -> Page:
    p = Page("rt", "3 System design - runtime", 1760, 1260)
    p.banner("System design: one call at run time",
             "Real-time data flow on Google Cloud with the latency budget, and the voice-clone call as a sequence.")
    # on-prem
    p.box("Contact centre (on-premises)", 30, 104, 230, 486, group_style(size=12))
    sbc = p.box("<b>SBC</b><br>" + small("SIPREC audio fork"), 48, 160, 194, 60, style("ext"))
    ivr = p.box("<b>IVR</b><br>" + small("intent, keypress timing"), 48, 240, 194, 56, style("ext"))
    ccp = p.box("<b>Contact-centre platform</b><br>" + small("CTI events, transfers"), 48, 326, 194, 60, style("ext"))
    desk = p.box("<b>Care agent desktop</b><br>" + small("Shield panel"), 48, 420, 194, 60, style("ext"))
    agent = p.box("<b>Care agent</b><br>" + small("approves actions"), 48, 510, 194, 56, style("human"))
    p.edge(desk, agent, st=EDGE + "startArrow=blockThin;startFill=1;")
    p.box("", 283, 112, 40, 36, gcp_icon("dedicated_interconnect"))
    p.text(small("all traffic via Cloud Interconnect", "#1A73E8", 10), 268, 150, 90, 40, align="center")
    # region + cluster
    p.box("Google Cloud region (e.g. us-east4), inside a VPC Service Controls perimeter", 370, 104, 1080, 486,
          group_style(stroke=RED, fill="#FFFFFF", size=12))
    p.box("GKE regional private cluster", 390, 134, 740, 446, group_style(stroke="#1A73E8", fill="#F8FBFF", size=12))
    media = p.box("<b>Media gateway + VAD</b><br>" + small("shield-media &#183; CPU"), 405, 166, 175, 58, style("work"))
    asr = p.box("<b>Streaming ASR</b><br>" + small("Riva Parakeet &#183; shield-asr &#183; L4"), 605, 166, 190, 58,
                style("ml"))
    ag = p.box("shield-agents &#183; LangGraph call-guardian service<br>" +
               small("stateless pods (CPU), state in Redis, scaled by KEDA on Pub/Sub backlog", "#555555", 10),
               655, 252, 460, 180, group_style(stroke="#3B6BB0", fill="#FFFFFF", dashed=False, size=12))
    chips = [("gatekeeper", "rules"), ("voice_forensics", "ml"), ("conversation_analyst", "rules"),
             ("verifier", "rules"), ("concierge", "rules"), ("risk_arbiter", "arbiter"), ("supervisor", "rules"),
             ("scribe", "rules")]
    for i, (k, cat) in enumerate(chips):
        r, c = divmod(i, 4)
        nm = NAME[k].replace(" (Supervisor)", "")
        p.box(nm, 667 + c * 111, 298 + r * 44, 104, 36, style(cat, 10, "spacing=2;"))
    p.text(small("specialists in parallel &#8804; 20 ms &#183; Arbiter + Supervisor &#8804; 10 ms", "#3B6BB0", 10),
           667, 390, 440, 30, align="center")
    gw = p.box("<b>Agent-desktop gateway</b><br>" + small("WebSocket, trust-token API<br>shield-api &#183; internal LB"),
               405, 330, 175, 72, style("work"))
    obs = p.box("<b>Observability</b><br>" + small("OpenTelemetry &#8594; Cloud Trace / Logging; LangSmith traces"),
                405, 470, 175, 82, style("work"))
    tri = p.box("<b>NVIDIA Triton</b><br>" + small("TitaNet-Large + Spectra-AASIST<br>challengers in shadow &#183; "
                                                   "shield-models &#183; L4"), 655, 468, 230, 84, style("ml"))
    nim = p.box("<b>Optional LLM</b><br>" + small("NVIDIA NIM &#183; shield-llm"), 905, 468, 160, 84, style("llm"))
    # managed services
    ps = p.box("<b>Pub/Sub</b><br>" + small("turn events; decisions to BigQuery"), 1165, 177, 40, 36,
               gcp_icon("cloud_pubsub"))
    redis = p.box("<b>Memorystore (Redis)</b><br>" + small("call state, checkpoints, 24 h"), 1165, 322, 40, 36,
                  gcp_icon("cloud_memorystore"))
    alloy = p.box("<b>AlloyDB (CMEK)</b><br>" + small("decisions, consent, voiceprints"), 1165, 392, 40, 36,
                  gcp_icon("cloud_sql"))
    vtx = p.box("<b>Vertex AI</b> (via PSC)<br>" + small("LLM option, Model Registry"), 1165, 478, 40, 36,
                gcp_icon("cloud_machine_learning"))
    bq = p.box("<b>BigQuery + Looker</b><br>" + small("outcomes, chip_cs Handoffs"), 1165, 536, 40, 36,
               gcp_icon("bigquery"))
    # flow
    p.edge(sbc, media, "1 caller audio (SIPREC)", lpos=-0.3)
    p.edge(media, asr)
    p.edge(asr, ps, "3 final transcript + timestamps &#8804; 300 ms", exit=(1, 0.5), entry=(0, 0.5), lpos=-0.05)
    p.edge(ps, ag, "4 turn event", exit=(0.5, 1), entry=(1, 0.3), pts=[(1185, 306)], lpos=-0.3)
    p.edge(ivr, ag, "intent, keypresses, CTI events (pre-answer)", exit=(1, 0.5), entry=(0, 0.09), lpos=-0.25)
    p.edge(ag, tri, "5 score voice &#8804; 150 ms", exit=(0.15, 1), entry=(0.3, 0), lpos=0.1)
    p.edge(ag, nim, "async", st=DASHED, exit=(0.6, 1), entry=(0.5, 0))
    p.edge(ag, vtx, "or", st=DASHED, exit=(0.95, 1), entry=(0, 0.5), pts=[(1092, 497)])
    p.edge(ag, redis, "state", exit=(1, 0.5), entry=(0, 0.5))
    p.edge(ag, alloy, "records", exit=(1, 0.79), entry=(0, 0.5))
    p.edge(ag, gw, "6 risk, hint", exit=(0, 0.6), entry=(1, 0.5))
    p.edge(gw, desk, "7 push &#8804; 100 ms", exit=(0, 0.7), entry=(1, 0.5), lpos=0.1)
    p.edge(gw, ccp, "trust token (CTI data)", exit=(0, 0.25), entry=(1, 0.5), lpos=0.1)
    # latency + fail-safe
    rows = design_table("Latency budget per caller turn")
    trs = "".join(f'<tr><td style="padding:3px 4px;border-top:1px solid #DDD">{esc(a)}</td>'
                  f'<td style="padding:3px 4px;border-top:1px solid #DDD;white-space:nowrap"><b>{esc(b)}</b></td></tr>'
                  for a, b in rows)
    p.box('<div style="text-align:left"><b style="font-size:13px">Latency budget per caller turn</b><br>'
          + small("targets, to be load-tested", "#777777") +
          f'<table style="font-size:11px;border-collapse:collapse;margin-top:4px;width:100%">{trs}</table></div>',
          1468, 104, 262, 296, style("ext", 11, "fillColor=#FFFFFF;align=left;verticalAlign=top;spacing=8;arcSize=3;"))
    p.box("<b>Fail-safe</b><br>Shield listens to a forked copy of the audio and is never in the media path, so it "
          "cannot drop a call. If it is down, the screen says \"standard verification\" and the call proceeds as "
          "today.", 1468, 416, 262, 174,
          style("ext", 12, f"strokeColor={RED};fillColor=#FFF7F7;align=left;verticalAlign=middle;spacingLeft=10;"
                           "arcSize=4;"))

    # sequence diagram
    top = 620
    p.box("Sequence: the voice-clone call (as replayed in the prototype)", 30, top, 1700, 620, group_style(size=13))
    lanes = ["Caller", NAME["gatekeeper"] + "<br>(IVR)", NAME["voice_forensics"], NAME["verifier"],
             NAME["risk_arbiter"], NAME["supervisor"].replace(" (Supervisor)", "<br>(Supervisor)"), "Care agent",
             NAME["scribe"]]
    cats = ["threat", "rules", "ml", "rules", "arbiter", "rules", "human", "rules"]
    xs = [130 + i * 210 for i in range(len(lanes))]
    for x, lane, cat in zip(xs, lanes, cats):
        p.box(f"<b>{lane}</b>", x - 85, top + 40, 170, 44, style(cat, 12))
        p.line((x, top + 84), (x, top + 600), st="endArrow=none;html=1;dashed=1;strokeColor=#9E9E9E;strokeWidth=1.2;"
                                                  "jumpStyle=none;")
    L = {k: i for i, k in enumerate(["caller", "gk", "vf", "ver", "arb", "sup", "agent", "scr"])}
    msgs = [("caller", "gk", "SIM change requested in the IVR; VoIP line, STIR/SHAKEN C"),
            ("gk", "arb", "high-risk request; starting risk"),
            ("caller", "vf", "turn 1: \"my phone was stolen, move my number\""),
            ("vf", "arb", "97 % synthetic; voiceprint 0.80 = match"),
            ("arb", "sup", "clone pattern: STEP_UP"),
            ("sup", "agent", "hint: ask the liveness phrase"),
            ("agent", "caller", "\"please repeat: silver maple eighteen\""),
            ("caller", "ver", "answers after 2.6 s (own baseline 1.1 s)"),
            ("ver", "arb", "liveness FAILED"),
            ("arb", "sup", "88 %: ESCALATE"),
            ("sup", "agent", "warm transfer to Fraud? (needs approval)"),
            ("agent", "sup", "approved (human_review)"),
            ("sup", "scr", "call ended"),
            ("scr", "agent", "handoff card + fraud referral: no re-asking")]
    for i, (a, b, text) in enumerate(msgs):
        y = top + 118 + i * 36
        ret = a == "agent" and b == "sup"
        st = (STRAIGHT + "verticalAlign=bottom;labelBackgroundColor=#FAFAFA;fontSize=11;endArrow=open;endFill=0;"
              "jumpStyle=none;" +
              ("dashed=1;" if ret else ""))
        p.line((xs[L[a]], y), (xs[L[b]], y), f"<b>{i + 1}</b> {text}", st=st)
    return p


# ---- page 4: GCP / GKE deployment ------------------------------------------------------------------------------------
def page_gke() -> Page:
    p = Page("gke", "4 GCP GKE deployment", 1760, 1040)
    p.banner("Deployment on Google Cloud (GKE)",
             "Production topology: private regional GKE cluster, managed data services inside a VPC Service Controls "
             "perimeter, private connectivity to the contact centre, signed and canaried releases.")
    # on-prem
    p.box("Contact centre and enterprise (on-premises)", 30, 104, 232, 640, group_style(size=12))
    sbc = p.box("<b>SBC</b><br>" + small("SIPREC audio fork"), 44, 180, 202, 50, style("ext"))
    ivr = p.box("<b>IVR</b><br>" + small("intent, keypress timing"), 44, 245, 202, 50, style("ext"))
    cti = p.box("<b>Contact-centre platform</b><br>" + small("CTI events, transfers"), 44, 310, 202, 50, style("ext"))
    desk = p.box("<b>Care agent desktops</b><br>" + small("Shield panel"), 44, 375, 202, 50, style("ext"))
    ent = p.box("<b>Enterprise systems</b><br>" + small("caller-ID reputation, account risk, billing, fraud cases, "
                                                       "customer app push"), 44, 620, 202, 80, style("ext"))
    p.box("", 280, 110, 36, 34, gcp_icon_below("dedicated_interconnect"))
    p.text(small("Cloud<br>Interconnect<br>(private)", "#1A73E8", 10), 266, 146, 64, 44, align="center")
    # cloud boundary, perimeter, cluster
    p.box("Google Cloud &#183; project shield-prod &#183; Shared VPC (the host project owns the network)", 330, 104,
          1400, 912, group_style(stroke="#1A73E8", fill="#FFFFFF", dashed=False, size=13))
    p.box("VPC Service Controls perimeter: audio, transcripts and voiceprints never leave it", 345, 136, 1370, 700,
          group_style(stroke=RED, fill="#FFFFFF", size=12, font=RED))
    p.box("GKE Standard &#183; regional private cluster &#183; Workload Identity &#183; Binary Authorization "
          "&#183; multi-zone", 420, 172, 742, 540, group_style(stroke="#1A73E8", fill="#F8FBFF", dashed=False, size=12))
    p.box("", 1118, 176, 36, 32, gcp_icon("container_engine"))
    ns = [("shield-media", "cpu-agents", ["Media gateway (SIPREC)", "voice-activity detection", "Deployment + HPA"]),
          ("shield-asr", "gpu-l4", ["NVIDIA Riva", "Parakeet streaming ASR", "word timestamps"]),
          ("shield-models", "gpu-l4", ["NVIDIA Triton: TitaNet-Large,", "Spectra-AASIST", "challengers in shadow"]),
          ("shield-agents", "cpu-agents", ["LangGraph call-guardian", "(8 real-time agents)", "KEDA on Pub/Sub backlog"]),
          ("shield-api", "cpu-agents", ["agent-desktop gateway", "(WebSocket), trust-token", "+ IVR/CTI API, internal LB"]),
          ("shield-llm", "gpu-llm (optional)", ["NVIDIA NIM (e.g. Nemotron)", "or Vertex AI via PSC",
                                                 "approved LLM only"]),
          ("shield-learning", "spot-gpu + cpu", ["Outcome Collector, Calibrator,", "Red Team, Model Steward",
                                                  "CronJobs / Vertex Pipelines"]),
          ("observability", "system", ["OpenTelemetry collector", "LangSmith (self-hosted", "option)"])]
    nsid = {}
    for i, (name, pool, lines) in enumerate(ns):
        r, c = divmod(i, 4)
        x, y = 435 + c * 180, 218 + r * 162
        cat = {"shield-models": "ml", "shield-asr": "ml", "shield-llm": "llm", "shield-learning": "learn"}.get(name,
                                                                                                             "work")
        fill, stroke = CAT[cat][0], CAT[cat][1]
        body = "<br>".join(lines)
        nsid[name] = p.box(f'<b>{name}</b><br>{small("pool: " + pool, stroke, 10)}<br>'
                           f'<span style="font-size:11px;font-weight:normal">{body}</span>', x, y, 170, 150,
                           group_style(stroke=stroke, fill=fill if cat != "work" else "#FFFFFF", dashed=(cat == "llm"),
                                       size=12).replace("spacingLeft=10;", "spacingLeft=34;spacingTop=8;"))
        p.box("", x + 6, y + 8, 24, 24, k8s_icon("ns"))
    p.text("<b>Node pools</b> " + small("autoscaled, spread across zones"), 435, 540, 400, 24, size=12)
    pools = [("system", "e2-standard-4", "compute_engine"), ("cpu-agents", "n2-standard-8", "compute_engine"),
             ("gpu-l4", "g2-standard-8, 1x L4", "gpu"), ("gpu-llm", "optional, for NIM", "gpu"),
             ("spot-gpu", "Red Team, batch", "gpu")]
    for i, (name, mach, icon) in enumerate(pools):
        x = 435 + i * 143
        p.box(f"<b>{name}</b><br>" + small(mach), x, 566, 133, 70, style("work", 11, "spacingTop=18;"))
        p.box("", x + 52, 570, 28, 24, gcp_icon(icon))
    p.text(small("GPU pools scale on Triton / Riva queue latency; CPU pools on Pub/Sub backlog (KEDA). "
                 "No public endpoints; only signed images are admitted.", "#555555", 11), 435, 646, 715, 40)
    # resilience
    p.box("<b>Resilience.</b> Warm standby region (e.g. us-central1) built from the same GitOps repo; AlloyDB "
          "cross-region replica; models in multi-region Artifact Registry / Cloud Storage. <b>Fail-safe:</b> if "
          "Shield is down, the agent's screen says so and calls proceed with standard verification.",
          420, 728, 742, 92, style("ext", 12, f"fillColor=#FFF7F7;strokeColor={RED};align=left;spacingLeft=12;"))
    # managed services
    def svc_group(title, x, y, w, items):
        h = 40 + 42 * len(items)
        p.box(title, x, y, w, h, group_style(stroke="#1A73E8", fill="#F8FBFF", size=12))
        for i, (icon, label) in enumerate(items):
            if icon:
                p.box(label, x + 12, y + 34 + i * 42, 32, 30, gcp_icon(icon))
            else:
                p.text("&#8226; " + label, x + 12, y + 34 + i * 42, w - 20, 30, size=12)
    svc_group("Data and events", 1180, 180, 255, [
        ("cloud_pubsub", "<b>Pub/Sub</b> " + small("turn, decision events")),
        ("cloud_memorystore", "<b>Memorystore</b> " + small("Redis: call state")),
        ("cloud_sql", "<b>AlloyDB</b> " + small("CMEK, Cloud HSM")),
        ("bigquery", "<b>BigQuery + Looker</b>"),
        ("cloud_storage", "<b>Cloud Storage</b> " + small("models, sets"))])
    svc_group("ML platform", 1180, 442, 255, [
        ("cloud_machine_learning", "<b>Vertex AI Pipelines</b><br>" + small("+ Model Registry")),
        ("cloud_machine_learning", "<b>Vertex AI</b> " + small("LLM option, PSC"))])
    svc_group("Networking", 1180, 578, 255, [
        ("virtual_private_cloud", "<b>Shared VPC</b> " + small("private subnets")),
        ("cloud_load_balancing", "<b>Internal load balancer</b>"),
        ("apigee_api_platform", "<b>Apigee</b> " + small("enterprise APIs"))])
    svc_group("Security", 1450, 180, 255, [
        ("key_management_service", "<b>Cloud KMS + HSM</b> " + small("CMEK")),
        ("cloud_iam", "<b>Workload Identity</b> " + small("IAM")),
        ("data_loss_prevention_api", "<b>Cloud DLP</b> " + small("redact before LLM")),
        ("cloud_armor", "<b>Cloud Armor</b> " + small("any external edge")),
        (None, "<b>Secret Manager</b>")])
    svc_group("Observability", 1450, 442, 255, [
        ("stackdriver", "<b>Cloud Monitoring</b> " + small("SLOs")),
        ("logging", "<b>Cloud Logging</b> " + small("audit")),
        ("trace", "<b>Cloud Trace</b> " + small("OpenTelemetry")),
        (None, "<b>LangSmith</b> " + small("self-hosted or SaaS + redaction"))])
    apg = p.box("", 365, 645, 32, 30, gcp_icon_below("apigee_api_platform"))
    p.text(small("Apigee", "#1A73E8", 10), 350, 676, 62, 16, align="center")
    # connections from the contact centre
    p.edge(sbc, nsid["shield-media"], "SIPREC audio", exit=(1, 0.5), entry=(0, 0.21), pts=[(410, 205), (410, 250)],
           lpos=-0.55)
    p.edge(ivr, nsid["shield-api"], "IVR events", exit=(1, 0.5), entry=(0, 0.13), pts=[(395, 270), (395, 400)],
           lpos=-0.6)
    p.edge(cti, nsid["shield-api"], "CTI, trust token", exit=(1, 0.5), entry=(0, 0.5), pts=[(375, 335), (375, 455)],
           lpos=-0.6, st=EDGE + "startArrow=blockThin;startFill=1;")
    p.edge(nsid["shield-api"], desk, "WebSocket", exit=(0, 0.87), entry=(1, 0.5), pts=[(355, 510), (355, 400)],
           lpos=0.45)
    p.edge(ent, apg, "private APIs", exit=(1, 0.5), entry=(0, 0.5), lpos=-0.3)
    # CI/CD
    p.box("Release pipeline (outside the perimeter)", 345, 852, 1370, 150, group_style(size=12))
    steps = [(None, "<b>Git repo</b><br>" + small("this code + Helm/Kustomize")),
             ("container_builder", "<b>Cloud Build</b><br>" + small("pytest incl. the 7 use cases")),
             ("container_registry", "<b>Artifact Registry</b><br>" + small("signed images")),
             ("key_management_service", "<b>Binary Authorization</b><br>" + small("only signed images run")),
             ("container_builder", "<b>Cloud Deploy</b><br>" + small("canary: shadow, 5 %, 100 %")),
             ("container_engine", "<b>GKE</b><br>" + small("prod + standby"))]
    prev = None
    for i, (icon, label) in enumerate(steps):
        x = 400 + i * 225
        if icon:
            cid = p.box(label, x + 60, 892, 40, 36, gcp_icon_below(icon))
        else:
            cid = p.box(label, x, 880, 160, 60, style("ext", 12))
        if prev:
            p.edge(prev, cid)
        prev = cid
    return p


# ---- page 5: learning loop + guardrails ------------------------------------------------------------------------------
def page_learning() -> Page:
    p = Page("learn", "5 Learning loop & guardrails", 1760, 1170)
    p.banner("Learning loop and guardrails",
             "How Shield improves every week without letting a model or an LLM change a customer outcome on its own.")
    inp = p.box("<b>Outcomes arrive days later</b><br>" + "<br>".join(
        "&#8226; " + t for t in ["fraud confirmed (fraud case system)", "credit reversed (billing)",
                                 "owner tapped 'Not me'", "SIM-swap complaint within 30 days",
                                 "agent thumbs up / down on hints", "human overrides at human_review"]),
        30, 110, 260, 150, style("ext", 12, "align=left;verticalAlign=top;spacingLeft=10;spacingTop=8;"))

    def lbox(key, x, y):
        a = AG[key]
        return p.box(f"<b>{a['name']}</b><br>" + small(a["goal"]) + "<br>" + small(a["when"], "#00796B"),
                     x, y, 250, 92, style("learn", 12))
    oc = lbox("outcome_collector", 470, 120)
    cal = lbox("calibrator", 760, 300)
    rt = lbox("red_team", 470, 480)
    ms = lbox("model_steward", 180, 300)
    p.text("<b>Weekly<br>learning loop</b>", 520, 330, 150, 50, size=15, align="center", color="#00796B")
    p.edge(inp, oc, "labels", exit=(1, 0.3), entry=(0, 0.5))
    p.edge(oc, cal, "labelled decisions", exit=(1, 0.5), entry=(0.5, 0), pts=[(885, 166)])
    p.edge(cal, rt, "proposed thresholds", exit=(0.5, 1), entry=(1, 0.5), pts=[(885, 526)])
    p.edge(rt, ms, "hard cases, catch rate per generator", exit=(0, 0.5), entry=(0.5, 1), pts=[(305, 526)])
    owner = p.box("<b>Model-risk owner</b><br>" + small("signs off every change"), 30, 470, 190, 60, style("human"))
    p.edge(ms, owner, "promotion request<br>+ evidence", exit=(0.25, 1), entry=(0.5, 0), lpos=-0.1)
    prod = p.box("Production agents (changed only after sign-off)", 300, 630, 700, 118,
                 group_style(stroke="#3B6BB0", fill="#F7FAFE", size=12))
    for i, (k, what, cat) in enumerate([("gatekeeper", "confirmed bad numbers", "rules"),
                                         ("voice_forensics", "promoted detector", "ml"),
                                         ("risk_arbiter", "re-tuned thresholds", "arbiter")]):
        p.box(f"<b>{NAME[k]}</b><br>" + small("&#8592; " + what, "#DDDDDD" if cat == "arbiter" else "#555555"),
              318 + i * 228, 664, 212, 66, style(cat, 12))
    p.edge(owner, prod, "approved", exit=(0.5, 1), entry=(0, 0.6), pts=[(125, 701)])
    p.edge(prod, inp, "new decisions", st=DASHED, exit=(1, 0.5), entry=(0.5, 0), pts=[(1030, 689), (1030, 96),
                                                                                       (160, 96)], lpos=0.35)
    p.box("<b>Promotion rule (Model Steward)</b><br>A challenger replaces the champion only if (1) it catches more fakes "
          "at the <b>same false-alarm rate</b> on held-out data, (2) all <b>seven verified use cases</b> still pass "
          "(pytest), and (3) the <b>model-risk owner signs off</b>.<br><b>First challenger:</b> Jegan's "
          "Spectra-AASIST + AASIST3 ensemble: 18/32 modern fakes vs 1/32 today at zero false alarms on a small, "
          "in-sample set. It stays in shadow until it is calibrated on real phone audio.<br><b>Red Team:</b> synthetic "
          "or consented voices only.", 30, 780, 970, 122,
          style("learn", 12, "align=left;verticalAlign=top;spacingLeft=12;spacingTop=8;fillColor=#FFFFFF;"))
    acts = "".join(f'<tr><td style="padding:2px 6px;border-top:1px solid #DDD">{esc(v[0])}</td>'
                   f'<td style="padding:2px 6px;border-top:1px solid #DDD;white-space:nowrap"><b>{esc(v[1])}</b></td></tr>'
                   for v in registry.NEXT_ACTIONS.values())
    p.box('<div style="text-align:left"><b style="font-size:13px">What the Supervisor may recommend, and who approves'
          f'</b><table style="font-size:11px;border-collapse:collapse;margin-top:4px;width:100%">{acts}</table></div>',
          30, 918, 600, 232, style("ext", 11, "fillColor=#FFFFFF;align=left;verticalAlign=top;spacing=8;arcSize=3;"))
    # autonomy ladder
    p.text("<b>Autonomy ladder</b> " + small("each level is earned with evidence from the one below"), 1040, 100,
           690, 28, size=15)
    levels = [lv for lv in registry.AUTONOMY if lv[0] != "-"]
    for i, (lvl, name, what, when) in enumerate(levels):
        y = 136 + (len(levels) - 1 - i) * 78
        x = 1040 + i * 40
        today = "today" in when.lower()
        p.box(f"<b>Level {lvl} &#183; {name}</b><br>{small(what)}<br>{small(when, RED if today else '#3B6BB0')}",
              x, y, 570, 68, style("rules", 12, (f"strokeColor={RED};strokeWidth=2.5;" if today else "") +
                                   "align=left;spacingLeft=12;"))
    never = [lv for lv in registry.AUTONOMY if lv[0] == "-"][0]
    p.box(f"<b>Never, at any level:</b> {esc(never[2])}", 1040, 456, 690, 46,
          style("threat", 13, "align=left;spacingLeft=12;"))
    rows = design_table("5. Guardrails")
    trs = "".join(f'<tr><td style="padding:3px 6px;border-top:1px solid #DDD;width:38%"><b>{esc(a)}</b></td>'
                  f'<td style="padding:3px 6px;border-top:1px solid #DDD">{esc(b)}</td></tr>' for a, b in rows)
    p.box('<div style="text-align:left"><b style="font-size:13px">Guardrails</b>'
          f'<table style="font-size:11px;border-collapse:collapse;margin-top:4px;width:100%">{trs}</table></div>',
          1040, 520, 690, 390, style("ext", 11, "fillColor=#FFFFFF;align=left;verticalAlign=top;spacing=8;arcSize=3;"))
    p.legend(1040, 930, ["rules", "ml", "arbiter", "human", "learn", "ext"], cols=2)
    return p


# ---- write ---------------------------------------------------------------------------------------------------------
PAGES = [page_hld, page_lld, page_runtime, page_gke, page_learning]


def main() -> None:
    pages = [f() for f in PAGES]
    xml = ('<?xml version="1.0" encoding="UTF-8"?>\n<mxfile host="drawio" agent="shield drawio_gen.py" version="24.7.0">'
           + "".join(pg.xml() for pg in pages) + "</mxfile>\n")
    OUT.write_text(xml)
    print(f"wrote {OUT.relative_to(REPO)} ({len(pages)} pages)")


if __name__ == "__main__":
    main()
