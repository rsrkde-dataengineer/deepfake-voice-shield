"""Generate agentic/docs/Shield_phase1_architecture.drawio (4 pages) for the phase-1 design:
1 flow (HLD), 2 LangGraph (LLD), 3 GCP GKE deployment, 4 models (ensemble, tuning, learning loops).

Thresholds and outcomes are read from shield/policy.py and the IVR menu from shield/ivr.py, so the diagram matches the
code. Plain Python (stdlib + the shield package).

    .venv/bin/python docs/build/drawio_gen.py
    .venv/bin/python docs/build/render_drawio.py docs/Shield_phase1_architecture.drawio docs/img flow lld gke models
"""
from __future__ import annotations

import html
import sys
from pathlib import Path

DOCS = Path(__file__).resolve().parents[1]
AGENTIC = DOCS.parent
REPO = AGENTIC.parent
sys.path.insert(0, str(AGENTIC))
import shield  # noqa: E402,F401
from shield import ivr, policy  # noqa: E402

OUT = DOCS / "Shield_phase1_architecture.drawio"
PRINCIPLE = "Models measure. Rules decide. The LLM explains. People approve."

INK, RED = "#141414", "#E0161E"
CAT = {   # key: (fill, stroke, font, extra style, legend label)
    "rules": ("#EAF1FB", "#3B6BB0", INK, "", "Rules (deterministic)"),
    "ml": ("#E6F4EA", "#2E7D32", INK, "", "ML model agent (measured)"),
    "llm": ("#F3EAFB", "#7B3FB5", INK, "dashed=1;", "LLM optional (template fallback)"),
    "orch": (INK, INK, "#FFFFFF", "", "Orchestrator (rules, not an LLM)"),
    "human": ("#FFF3E0", "#E08A00", INK, "", "Person"),
    "gcp": ("#E8F0FE", "#1A73E8", INK, "", "Google Cloud managed service"),
    "ext": ("#F4F4F4", "#8C8C8C", INK, "", "Existing / external system"),
    "threat": ("#FDECEC", RED, INK, "", "Caller (customer, bot or impostor)"),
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
RED_EDGE = EDGE.replace("strokeColor=#555555;", f"strokeColor={RED};").replace("fontColor=#333333;", f"fontColor={RED};")
GREEN_EDGE = EDGE.replace("strokeColor=#555555;", "strokeColor=#2E7D32;").replace("fontColor=#333333;",
                                                                                  "fontColor=#2E7D32;")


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
        p = PRINCIPLE.replace("People approve.", f'<font color="#FF5A5F">People approve.</font>')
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


def table_html(title: str, header: list[str], rows: list[list[str]], widths: list[str] | None = None) -> str:
    th = "".join(f'<td style="padding:3px 6px;background:#141414;color:#fff"><b>{esc(h)}</b></td>' for h in header)
    trs = ""
    for r in rows:
        tds = "".join(f'<td style="padding:3px 6px;border-top:1px solid #DDD;vertical-align:top'
                      f'{";width:" + widths[i] if widths else ""}">{c}</td>' for i, c in enumerate(r))
        trs += f"<tr>{tds}</tr>"
    return (f'<div style="text-align:left"><b style="font-size:14px">{esc(title)}</b>'
            f'<table style="font-size:11px;border-collapse:collapse;margin-top:6px;width:100%"><tr>{th}</tr>{trs}'
            f"</table></div>")


ACTION_COLOR = {"PROCEED": "#2E7D32", "VERIFY": "#B26A00", "ESCALATE": RED, "CONSENT": "#1A73E8",
                "STANDARD": "#5F6368", "CHECKING": "#0E7490"}


def decision_rows() -> list[list[str]]:
    P = policy
    when = {
        "AI_VOICE": f"spoof &#8805; {P.AI_VOICE_AT:.0%}",
        "AI_ASSISTANT": f"spoof &#8805; {P.AI_VOICE_AT:.0%} and the caller says it is an AI assistant",
        "UNSURE": f"{P.UNSURE_AT:.0%} &#8804; spoof &lt; {P.AI_VOICE_AT:.0%} (any voiceprint)",
        "VERIFIED": f"spoof &lt; {P.UNSURE_AT:.0%} and voiceprint &#8805; {P.MATCH_AT:.2f}",
        "WEAK_MATCH": f"spoof &lt; {P.UNSURE_AT:.0%} and voiceprint {P.NOT_HOLDER_AT:.2f}-{P.MATCH_AT:.2f}",
        "NOT_HOLDER": f"spoof &lt; {P.UNSURE_AT:.0%} and voiceprint &#8804; {P.NOT_HOLDER_AT:.2f}",
        "NO_VOICEPRINT": f"spoof &lt; {P.UNSURE_AT:.0%}, no voiceprint on file",
        "TOO_SHORT": f"less than {P.MIN_SPEECH_SECONDS:.0f} s of speech",
        "CHECKING": "the agent check has not heard the caller yet",
        "NOT_SCREENED": "IVR option not in the pilot",
    }
    rows = []
    for k, (action, label, nxt, _) in P.OUTCOMES.items():
        mark = " <b>*</b>" if k in P.NOT_SURE else ""
        rows.append([when[k] + mark, f'<b><font color="{ACTION_COLOR[action]}">{action}</font></b>', esc(label),
                     esc(nxt)])
    return rows


# ---- page 1: the flow (HLD) ----------------------------------------------------------------------------------------
def page_flow() -> Page:
    P = policy
    p = Page("flow", "1 Flow (HLD)", 2000, 1100)
    p.banner("Deepfake Voice Shield, phase 1: catch the deepfake where Shield can hear it",
             "Voice IVR: check the voice in the IVR. Keypad IVR: check the first 15 seconds with the care agent. "
             "IVR not sure: check in both. Same three agents, same rules, two places.")
    p.box("1 &#183; IN THE IVR", 290, 100, 440, 600, group_style(stroke="#0E7490", fill="#F5FBFC", size=13,
                                                                  font="#0E7490"))
    p.box("2 &#183; WITH THE CARE AGENT (first 15 s of the call)", 760, 100, 440, 600,
          group_style(stroke="#E08A00", fill="#FFFBF5", size=13, font="#B26A00"))
    caller = p.box("<b>Caller</b><br>" + small("customer, AI bot, voice clone or human impostor") + "<br>" +
                   small("calls, picks option 7 (save desk)", "#333333", 11), 30, 330, 220, 100, style("threat"))
    voice = p.box("<b>Voice IVR</b> " + small("the caller speaks") + "<br>" + small(
        '"Please repeat: <i>silver maple eighteen</i>" + reason for calling &#8594; ~15 s answer', "#333333", 11),
        310, 145, 400, 72, style("ext", 12))
    ivr_check = p.box("<b>IVR check</b> " + small("POST /ivr/screen", "#DDDDDD") + "<br>" + small(
        "Orchestrator &#8594; Synthetic Voice Agent &#8594; Similarity Agent &#8594; Recommendation Agent, on the "
        "caller's answer", "#DDDDDD", 11), 310, 262, 400, 92, style("orch", 13))
    contain_ivr = p.box(f'<b><font color="{RED}">Contained in the IVR</font></b><br>' + small(
        "no self-service; the IVR routes the call to the fraud desk with the card. Never hung up.", "#333333", 11),
        310, 420, 250, 100, style("threat", 12))
    keypad = p.box("<b>Keypad IVR</b> " + small("touch-tone only") + "<br>" + small(
        "the caller only presses keys: no voice to check in the IVR", "#333333", 11), 310, 590, 400, 72,
        style("ext", 12))
    desk = p.box("<b>Care agent</b><br>" + small("card + trust token: PROCEED &#183; VERIFY &#183; CONSENT. A "
                                                 "verified caller is not asked again, also after a transfer"),
                 780, 145, 400, 90, style("human", 13))
    agent_check = p.box("<b>Agent check</b> " + small("POST /call/screen", "#DDDDDD") + "<br>" + small(
        "the same agents on the first 15 s of the caller's speech with the agent (plus the IVR answer, if any); the "
        "card says CHECKING until then", "#DDDDDD", 11), 780, 370, 400, 104, style("orch", 13))
    contain_call = p.box(f'<b><font color="{RED}">Contained during the agent call</font></b><br>' + small(
        "the card turns red: no credits or changes; the agent transfers the call to the fraud desk. Never hung up.",
        "#333333", 11), 780, 572, 400, 90, style("threat", 12))
    p.edge(caller, voice, "speaks", exit=(0.5, 0), entry=(0, 0.5), pts=[(140, 181)])
    p.edge(caller, keypad, "presses keys", exit=(0.5, 1), entry=(0, 0.5), pts=[(140, 626)])
    p.edge(voice, ivr_check, "~15 s answer")
    p.edge(ivr_check, contain_ivr, f"AI voice (spoof &#8805; {P.AI_VOICE_AT:.0%})", st=RED_EDGE, exit=(0.3, 1),
           entry=(0.5, 0), pts=[(430, 395), (435, 395)], lpos=-0.2)
    p.edge(ivr_check, desk, "A &#183; sure", st=GREEN_EDGE, exit=(1, 0.2), entry=(0, 0.75),
           pts=[(745, 280), (745, 212)], lpos=-0.1)
    p.edge(ivr_check, agent_check, "", st=EDGE.replace("strokeColor=#555555;", "strokeColor=#E08A00;"),
           exit=(1, 0.8), entry=(0, 0.3), pts=[(745, 336), (745, 401)])
    p.edge(keypad, agent_check, "", exit=(1, 0.5), entry=(0, 0.75), pts=[(745, 626), (745, 448)])
    p.text("<b>C &#183; not sure:</b> listen longer", 786, 334, 180, 26, size=12, color="#B26A00")
    p.text("<b>B &#183; no voice</b> in the IVR", 786, 480, 180, 26, size=12, color="#333333")
    p.edge(agent_check, desk, "human voice", st=GREEN_EDGE, exit=(0.5, 0), entry=(0.5, 1))
    p.edge(agent_check, contain_call, f"AI voice (spoof &#8805; {P.AI_VOICE_AT:.0%})", st=RED_EDGE, exit=(0.5, 1),
           entry=(0.5, 0))
    p.text(small(f"Not sure = less than {P.MIN_SPEECH_SECONDS:.0f} s of speech, spoof {P.UNSURE_AT:.0%}-"
                 f"{P.AI_VOICE_AT:.0%}, or a weak voiceprint ({P.NOT_HOLDER_AT:.2f}-{P.MATCH_AT:.2f})", "#B26A00",
                 11), 575, 520, 150, 70)
    # inside every check: the same agents
    p.box("Inside every check: the same agents and the same rules", 30, 730, 1170, 170, group_style(size=12))
    orch = p.box("<b>Orchestrator</b><br>" + small("rules, not an LLM: where to listen, which agent next",
                                                   "#DDDDDD", 11), 50, 770, 240, 100, style("orch", 13))
    syn = p.box("<b>Synthetic Voice Agent</b><br>" + small("Spectra-AASIST (ML)") + "<br>" + small(
        "Is this a real human voice? Always first", "#333333", 11) + "<br>" + small(
        "AASIST3 ensemble: shadow only", "#7B3FB5", 10), 330, 770, 250, 100, style("ml", 13))
    sim = p.box("<b>Similarity Agent</b><br>" + small("NVIDIA TitaNet-Large (ML)") + "<br>" + small(
        "Is it the account holder? Only if the voice is not clearly AI", "#333333", 11), 620, 770, 250, 100,
        style("ml", 13))
    rec = p.box("<b>Recommendation Agent</b><br>" + small("decision table + optional LLM story (checked)",
                                                          "#333333", 11) + "<br>" + small(
        "card &#183; next step &#183; trust token", "#7B3FB5", 11), 910, 770, 270, 100, style("llm", 13))
    p.edge(orch, syn, "1")
    p.edge(syn, sim, "2")
    p.edge(sim, rec, "3")
    # right: the three paths, the decision table, why
    p.box("<b>Where Shield listens</b><br>"
          "<b>A &#183; Voice IVR, sure:</b> decided in the IVR. An AI voice is contained there; a verified caller "
          "reaches the agent with a trust token.<br>"
          "<b>B &#183; Keypad IVR:</b> no voice in the IVR, so Shield checks the first 15 s with the care agent. An "
          "AI voice is contained during the call.<br>"
          "<b>C &#183; Voice IVR, not sure:</b> listen longer. The agent check scores the IVR answer plus the first "
          "15 s with the agent, and decides.",
          1230, 100, 740, 150, style("rules", 13, "align=left;verticalAlign=top;spacingLeft=12;spacingTop=8;"))
    p.box(table_html("Decision table (shield/policy.py): rules decide, the LLM never does. * = not sure in the IVR: "
                     "listen longer with the agent",
                     ["When", "Action", "Outcome", "Next step for the care agent"], decision_rows(),
                     ["24%", "11%", "22%", "43%"]),
          1230, 270, 740, 545, style("ext", 11, "fillColor=#FFFFFF;align=left;verticalAlign=top;spacing=10;arcSize=2;"))
    p.box("<b>Why synthetic first?</b> A voice clone matches the voiceprint (our clone: 0.79; 97 % of clones in our "
          "test did), so a voiceprint pass alone would let it in. <b>Why similarity for human voices?</b> Impostors "
          "and bill negotiators are real people (spoof 1-3 %): only the voiceprint catches them. "
          "<b>Never hang up:</b> Shield recommends; people act.",
          1230, 835, 740, 100, style("rules", 12, "align=left;verticalAlign=top;spacingLeft=12;spacingTop=8;"))
    p.legend(30, 925, ["orch", "ml", "llm", "ext", "human", "threat"], cols=3, extra_edges=False)
    p.principle(1045)
    return p


# ---- page 2: LangGraph (LLD) ---------------------------------------------------------------------------------------
def page_lld() -> Page:
    p = Page("lld", "2 LangGraph (LLD)", 1700, 980)
    p.banner("Low-level design: the LangGraph graph as built (agentic/shield)",
             "Hub and spoke: every agent returns to the orchestrator, which routes on the shared state, including "
             "where to listen (IVR or agent call). Every node is a LangSmith span.")
    start = p.box("START", 60, 130, 90, 40, "ellipse;whiteSpace=wrap;html=1;fillColor=#141414;fontColor=#FFFFFF;"
                  "strokeColor=none;fontStyle=1;" + FONT)
    intake = p.box("<b>ivr_intake</b><br>" + small("agents/orchestrator.py") + "<br>" + small(
        "option, screened?, IVR type,<br>the IVR answer (voice IVR)"), 200, 110, 230, 80, style("rules", 13))
    agent_in = p.box("<b>agent_intake</b><br>" + small("agents/orchestrator.py") + "<br>" + small(
        "first 15 s with the care agent<br>(+ the IVR answer)"), 880, 110, 250, 80, style("rules", 13))
    orch = p.box("<b>orchestrator</b><br>" + small("agents/orchestrator.py", "#DDDDDD") + "<br>" + small(
        "sets state.next", "#DDDDDD"), 520, 250, 230, 80, style("orch", 13))
    syn = p.box("<b>synthetic</b><br>" + small("agents/voice.py") + "<br>" + small(
        "Spectra-AASIST &#8594; state.synthetic"), 140, 420, 240, 80, style("ml", 13))
    sim = p.box("<b>similarity</b><br>" + small("agents/voice.py") + "<br>" + small(
        "TitaNet &#8594; state.similarity"), 890, 420, 240, 80, style("ml", 13))
    rec = p.box("<b>recommendation</b><br>" + small("agents/recommendation.py") + "<br>" + small(
        "policy.decide() + story + card + token"), 515, 580, 240, 80, style("llm", 13))
    end = p.box("END", 590, 720, 90, 40, "ellipse;whiteSpace=wrap;html=1;fillColor=#141414;fontColor=#FFFFFF;"
                "strokeColor=none;fontStyle=1;" + FONT)
    p.edge(start, intake)
    p.edge(intake, orch, exit=(1, 0.5), entry=(0.5, 0), pts=[(635, 150)])
    p.edge(orch, agent_in, "next = agent_intake<br>(keypad IVR, or not sure in the IVR)", exit=(0.75, 0),
           entry=(0, 0.75), pts=[(692, 170)], lpos=0.4, loff=(-40, -22))
    p.edge(agent_in, orch, "", st=DASHED, exit=(0.25, 1), entry=(1, 0.2), pts=[(942, 266)])
    p.edge(orch, syn, "next = synthetic<br>(no spoof score yet)", exit=(0, 0.5), entry=(0.5, 0), pts=[(260, 290)])
    p.edge(syn, orch, "", st=DASHED, exit=(0.75, 0), entry=(0.25, 1), pts=[(320, 375), (577, 375)])
    p.edge(orch, sim, f"next = similarity<br>(spoof &lt; {policy.AI_VOICE_AT:.0%}, or "
                      "SHIELD_ALWAYS_SIMILARITY=1)", exit=(1, 0.5), entry=(0.5, 0), pts=[(1010, 290)])
    p.edge(sim, orch, "", st=DASHED, exit=(0.25, 0), entry=(0.75, 1), pts=[(950, 375), (692, 375)])
    p.edge(orch, rec, "next = recommendation<br>(a sure check, the agent check done,<br>CHECKING, or not screened)",
           exit=(0.5, 1), entry=(0.5, 0), lpos=0.3)
    p.edge(rec, end)
    p.text(small("dashed = back to the orchestrator", "#555555", 11), 140, 520, 300, 20)
    st_rows = [["call_id / request", "input: a demo call, or a live request (account, option, IVR type, WAVs)"],
               ["ivr_type / ivr_seconds / upto", "demo: voice or keypad, length of the IVR answer; stop after the IVR?"],
               ["ivr", "option, option_name, screened, ivr_type, transcript, ani, live"],
               ["account", "fictional account (accounts.json): name, voiceprint path, phone on file"],
               ["check", "the check in progress: where (ivr / agent), seconds of speech, transcript"],
               ["synthetic / similarity", "this check's spoof probability / voiceprint score, verdicts"],
               ["checks", "append-only: each finished check (where, scores, outcome)"],
               ["next", "the orchestrator's routing decision"],
               ["decision", "outcome, action, next_step, verified, where, path (A/B/C), route, evidence"],
               ["recommendation", "story, story_source (LLM checked / template), card, trust_token"],
               ["trace", "append-only list: one line per step (terminal, UI, LangSmith)"]]
    p.box(table_html("Shared state (shield/state.py)", ["Field", "Contents"],
                     [[f"<b>{a}</b>", esc(b)] for a, b in st_rows], ["28%", "72%"]),
          1180, 100, 490, 400, style("ext", 11, "fillColor=#FFFFFF;align=left;verticalAlign=top;spacing=10;arcSize=2;"))
    guards = [["LLM never decides", "action and next step come from policy.decide(); the LLM only writes the story"],
              ["Story check", "must contain the action word; no 'verified' unless PROCEED; no 'hang up'; "
                              "&#8804; 700 chars; else template"],
              ["LLM down / not approved", "template story; everything else unchanged"],
              ["Models", "thresholds calibrated on held-out LibriSpeech over a G.711 phone line"],
              ["AASIST3 ensemble", "shadow only: in-sample result, missed 3 fakes the champion caught"]]
    p.box(table_html("Guardrails", ["Rule", "How"], [[f"<b>{a}</b>", b] for a, b in guards], ["30%", "70%"]),
          1180, 520, 490, 250, style("ext", 11, "fillColor=#FFFFFF;align=left;verticalAlign=top;spacing=10;arcSize=2;"))
    files = [["shield/api.py", "FastAPI: POST /ivr/screen, POST /call/screen"],
             ["shield/graph.py", "the graph + screen()"], ["shield/policy.py", "thresholds + decision table"],
             ["shield/ivr.py", "menu, IVR types, sample windows"],
             ["shield/models.py", "stored or live model scores"],
             ["shield/run.py · ui/app.py", "terminal and browser views"]]
    p.box(table_html("Code map (agentic/)", ["File", "Role"], [[f"<b>{a}</b>", b] for a, b in files], ["42%", "58%"]),
          60, 690, 420, 250, style("ext", 11, "fillColor=#FFFFFF;align=left;verticalAlign=top;spacing=10;arcSize=2;"))
    return p


# ---- page 3: GCP GKE --------------------------------------------------------------------------------------------------
def page_gke() -> Page:
    p = Page("gke", "3 GCP GKE deployment", 1700, 1000)
    p.banner("Deployment on Google Cloud (GKE)",
             "Small footprint for phase 1: one CPU pool for the API and agents, one L4 GPU pool for the two models. "
             "Private connectivity, data inside a VPC Service Controls perimeter.")
    p.box("Contact centre (on-premises)", 30, 104, 240, 470, group_style(size=12))
    ivrb = p.box("<b>IVR platform</b><br>" + small("option 7; voice IVR: ~15 s answer; keypad: no audio"), 44, 150,
                 212, 60, style("ext"))
    cti = p.box("<b>Contact-centre platform</b><br>" + small("audio fork: first 15 s with the agent; transfers carry "
                                                             "the trust token"), 44, 240, 212, 66, style("ext"))
    desk = p.box("<b>Care agent desktop</b><br>" + small("handoff card"), 44, 330, 212, 56, style("ext"))
    push = p.box("<b>Customer app push</b><br>" + small("VERIFY / CONSENT confirmations"), 44, 420, 212, 56,
                 style("ext"))
    p.box("", 292, 96, 36, 34, gcp_icon_below("dedicated_interconnect"))
    p.text(small("Interconnect", "#1A73E8", 10), 270, 130, 80, 16, align="center")
    p.box("Google Cloud &#183; project shield-prod", 350, 104, 1320, 870,
          group_style(stroke="#1A73E8", fill="#FFFFFF", dashed=False, size=13))
    p.box("VPC Service Controls perimeter: audio, voiceprints and decisions stay inside", 365, 136, 1290, 600,
          group_style(stroke=RED, fill="#FFFFFF", size=12, font=RED))
    ilb = p.box("", 395, 230, 34, 32, gcp_icon_below("cloud_load_balancing"))
    p.text(small("Internal LB", "#1A73E8", 10), 378, 266, 70, 16, align="center")
    p.box("GKE Standard &#183; regional private cluster &#183; Workload Identity &#183; Binary Authorization", 470,
          172, 700, 420, group_style(stroke="#1A73E8", fill="#F8FBFF", dashed=False, size=12))
    p.box("", 1126, 176, 36, 32, gcp_icon("container_engine"))
    api = p.box('<b>shield-api</b><br>' + small("pool: cpu (n2-standard-4)", "#5F6368") + '<br><span style="font-size:'
                '11px;font-weight:normal">FastAPI /ivr/screen,<br>/call/screen; LangGraph:<br>orchestrator + 3 agents<br>'
                'HPA on requests/s</span>', 490, 220, 200, 160,
                group_style(stroke="#5F6368", fill="#FFFFFF", dashed=False, size=12).replace(
                    "spacingLeft=10;", "spacingLeft=34;spacingTop=8;"))
    p.box("", 496, 228, 24, 24, k8s_icon("ns"))
    mdl = p.box('<b>shield-models</b><br>' + small("pool: gpu-l4 (g2-standard-8)", "#2E7D32") +
                '<br><span style="font-size:11px;font-weight:normal">NVIDIA Triton:<br>Spectra-AASIST + TitaNet<br>'
                '&lt; 1 s per sample<br>AASIST3 in shadow</span>', 730, 220, 200, 160,
                group_style(stroke="#2E7D32", fill="#E6F4EA", dashed=False, size=12).replace(
                    "spacingLeft=10;", "spacingLeft=34;spacingTop=8;"))
    p.box("", 736, 228, 24, 24, k8s_icon("ns"))
    llm = p.box('<b>LLM (optional)</b><br>' + small("approved model only", "#7B3FB5") +
                '<br><span style="font-size:11px;font-weight:normal">Vertex AI via Private<br>Service Connect, or<br>'
                'NVIDIA NIM on GKE</span>', 960, 220, 190, 160,
                group_style(stroke="#7B3FB5", fill="#F3EAFB", dashed=True, size=12))
    p.text("<b>Node pools</b> " + small("autoscaled, multi-zone"), 490, 400, 400, 24, size=12)
    for i, (name, mach, icon) in enumerate([("system", "e2-standard-4", "compute_engine"),
                                             ("cpu", "n2-standard-4, 2-6 nodes", "compute_engine"),
                                             ("gpu-l4", "g2-standard-8, 1x L4, 1-3 nodes", "gpu")]):
        x = 490 + i * 220
        p.box(f"<b>{name}</b><br>" + small(mach), x, 428, 200, 70, style("work", 11, "spacingTop=18;"))
        p.box("", x + 86, 432, 28, 24, gcp_icon(icon))
    p.text(small("One or two 15 s samples are scored per screened call, so one L4 serves thousands of calls an hour. "
                 "No public endpoints; only signed images run.", "#555555", 11), 490, 510, 660, 40)

    def svc_group(title, x, y, w, items):
        h = 40 + 42 * len(items)
        p.box(title, x, y, w, h, group_style(stroke="#1A73E8", fill="#F8FBFF", size=12))
        for i, (icon, label) in enumerate(items):
            if icon:
                p.box(label, x + 12, y + 34 + i * 42, 32, 30, gcp_icon(icon))
            else:
                p.text("&#8226; " + label, x + 12, y + 34 + i * 42, w - 20, 30, size=12)
    svc_group("Data", 1190, 172, 220, [
        ("cloud_sql", "<b>AlloyDB</b> " + small("voiceprints, CMEK")),
        ("cloud_memorystore", "<b>Memorystore</b> " + small("trust tokens, 60 min")),
        ("cloud_pubsub", "<b>Pub/Sub</b> " + small("decision events")),
        ("bigquery", "<b>BigQuery + Looker</b> " + small("outcomes")),
        ("cloud_storage", "<b>Cloud Storage</b> " + small("model weights"))])
    svc_group("Security", 1425, 172, 220, [
        ("key_management_service", "<b>Cloud KMS</b> " + small("CMEK")),
        ("cloud_iam", "<b>Workload Identity</b>"),
        (None, "<b>Secret Manager</b> " + small("API keys")),
        ("data_loss_prevention_api", "<b>Cloud DLP</b> " + small("before the LLM"))])
    svc_group("Observability", 1425, 400, 220, [
        ("stackdriver", "<b>Cloud Monitoring</b>"), ("logging", "<b>Cloud Logging</b> " + small("audit")),
        (None, "<b>LangSmith</b> " + small("traces, redacted"))])
    p.box("<b>Fail-safe:</b> Shield is not in the audio path. If it is down or slow (&gt; 2 s), the IVR routes the "
          "call as today and the agent's screen says 'Shield unavailable: standard verification'.", 490, 610, 660, 70,
          style("ext", 12, f"fillColor=#FFF7F7;strokeColor={RED};align=left;spacingLeft=12;"))
    p.edge(ivrb, ilb, "POST /ivr/screen", exit=(1, 0.5), entry=(0, 0.5), pts=[(360, 180), (360, 246)], lpos=-0.4)
    p.edge(ilb, api, exit=(1, 0.5), entry=(0, 0.17))
    p.edge(api, mdl, "gRPC", exit=(1, 0.3), entry=(0, 0.3))
    p.edge(api, llm, "story (optional)", st=DASHED, exit=(0.5, 0), entry=(0.5, 0), pts=[(590, 200), (1055, 200)],
           lpos=0.3)
    p.edge(api, cti, "decision + trust token", exit=(0, 0.6), entry=(1, 0.5), pts=[(450, 316), (450, 273)], lpos=0.5)
    p.edge(cti, ilb, "POST /call/screen", exit=(1, 0.2), entry=(0, 0.85), pts=[(375, 253), (375, 257)], lpos=-0.5,
           loff=(0, -10))
    p.edge(cti, desk, "card", exit=(0.5, 1), entry=(0.5, 0))
    p.edge(api, push, "push request", st=DASHED, exit=(0, 0.9), entry=(1, 0.5), pts=[(440, 364), (440, 448)],
           lpos=0.5)
    p.box("Release pipeline", 365, 760, 1290, 190, group_style(size=12))
    steps = [(None, "<b>Git repo</b><br>" + small("agentic/ + Helm")),
             ("container_builder", "<b>Cloud Build</b><br>" + small("pytest: 7 demo calls + guardrails")),
             ("container_registry", "<b>Artifact Registry</b><br>" + small("signed images")),
             ("key_management_service", "<b>Binary Authorization</b>"),
             ("container_builder", "<b>Cloud Deploy</b><br>" + small("shadow &#8594; 5 % &#8594; 100 %")),
             ("container_engine", "<b>GKE</b>")]
    prev = None
    for i, (icon, label) in enumerate(steps):
        x = 400 + i * 210
        cid = (p.box(label, x + 55, 812, 40, 36, gcp_icon_below(icon)) if icon
               else p.box(label, x, 800, 150, 60, style("ext", 12)))
        if prev:
            p.edge(prev, cid)
        prev = cid
    return p


# ---- page 4: the models in detail: scoring, tuning, learning loops ---------------------------------------------------
# Measured numbers are from reports/eval.json (held-out LibriSpeech), the 103-voice run and the few-shot check of
# 7 Dec 2026 (svp/voice_library.py, svp/fewshot_check.py) and the ensemble review (svp/jegan_*.py). Phone line = 8 kHz G.711.
def page_models() -> Page:
    P = policy
    p = Page("models", "4 Models: ensemble, tuning, learning loops", 2000, 1530)
    p.banner("Models in detail: how they score, how we tuned them, how they learn",
             "Phase 1 runs Spectra-AASIST and NVIDIA TitaNet. The AASIST3 ensemble and the few-shot detector are "
             "challengers: measured, not shipped. Numbers on the phone line (8 kHz G.711), on small sets made by the team.")
    ml, rules = style("ml", 12), style("rules", 12)

    def chain(x, y, w, items, h=56, gap=26):
        ids = []
        for i, (label, st) in enumerate(items):
            ids.append(p.box(label, x, y + i * (h + gap), w, h, st))
            if i:
                p.edge(ids[-2], ids[-1])
        return ids

    # A: the champion
    p.box("A &#183; Synthetic voice today (champion): Spectra-AASIST", 30, 100, 560, 500,
          group_style(stroke="#2E7D32", fill="#F6FBF7", font="#2E7D32"))
    chain(60, 145, 500, [
        ("<b>Caller speech</b><br>" + small(f"16 kHz mono; decide from {P.MIN_SPEECH_SECONDS:.0f} s of speech"),
         style("threat", 12)),
        ("<b>~4 s windows</b><br>" + small("the whole sample, scored window by window"), rules),
        ("<b>Spectra-AASIST</b> " + small("pinned revision eb65c26") + "<br>" + small("bona-fide logit per window"), ml),
        ("<b>Mean logit &#8594; probability</b><br>" + small("p = sigmoid(&#8722;1.140625 &#8722; mean logit); "
                                                              "0.5 = the model card's line"), rules),
        ("<b>Policy bands</b> " + small("shield/policy.py") + "<br>" + small(
            f"&#8805; {P.AI_VOICE_AT:.2f} AI_VOICE &#183; {P.UNSURE_AT:.2f}-{P.AI_VOICE_AT:.2f} UNSURE (listen longer) "
            f"&#183; &lt; {P.UNSURE_AT:.2f} human &#8594; voiceprint"), rules),
    ])
    p.text(small("Held-out test-clean, phone: 0 of 120 real voices flagged, 82 of 82 fakes caught. Our 103 voices: "
                 "80 of 98 AI voices caught, 0 of 4 real flagged.", "#2E7D32", 11), 60, 548, 500, 40)

    # B: the ensemble challenger
    p.box("B &#183; Ensemble in testing (challenger, shadow only): Spectra-AASIST + AASIST3", 620, 100, 760, 500,
          group_style(stroke="#7B3FB5", fill="#FBF8FE", font="#7B3FB5"))
    b1 = p.box("<b>Caller speech</b>", 640, 145, 400, 44, style("threat", 12))
    b2 = p.box("<b>Windows 4.04 s, hop 2.02 s</b><br>" + small("RMS silence gate, then pre-emphasis"), 640, 215, 400,
               56, rules)
    b3a = p.box("<b>Spectra-AASIST</b><br>" + small("rev eb65c26 &#183; logit per window"), 640, 300, 190, 56, ml)
    b3b = p.box("<b>Spectra-AASIST3</b><br>" + small("rev bc0ded8 &#183; logit per window"), 850, 300, 190, 56, ml)
    b4a = p.box("<b>Worst window</b><br>" + small("lowest bona-fide logit"), 640, 385, 190, 50, rules)
    b4b = p.box("<b>Worst window</b><br>" + small("lowest bona-fide logit"), 850, 385, 190, 50, rules)
    b5 = p.box("<b>AI voice if min(worst&#8321;, worst&#8323;) &lt; line</b><br>" + small(
        "one model is enough &#183; line 0 as published, &#8722;3.54 safe"), 640, 465, 400, 56, rules)
    for a, b in ((b1, b2), (b3a, b4a), (b3b, b4b)):
        p.edge(a, b)
    p.edge(b2, b3a, exit=(0.25, 1), entry=(0.5, 0))
    p.edge(b2, b3b, exit=(0.75, 1), entry=(0.5, 0))
    p.edge(b4a, b5, exit=(0.5, 1), entry=(0.25, 0))
    p.edge(b4b, b5, exit=(0.5, 1), entry=(0.75, 0))
    p.box(table_html("Where to put the line", ["Detector · line", "Held-out real flagged", "AI caught"], [
        ["Today &#183; 0.5", "0 of 240", "5 of 32 modern"],
        ["Ensemble &#183; 0 (published)", "23 of 240", "32 of 32 modern"],
        ["Ensemble &#183; &#8722;2.50 (1 %)", "1 of 240", "28 of 32 modern"],
        ["Ensemble &#183; &#8722;3.54 (0 %)", "0 of 240", "18 of 32 modern"],
        ["<b>Our 103 voices, phone:</b> today", "0 of 4", "80 of 98"],
        ["ensemble &#183; 0", "1 of 4", "98 of 98"],
        ["ensemble &#183; &#8722;3.54", "0 of 4", "86 of 98"],
    ], ["46%", "28%", "26%"]), 1060, 140, 305, 330,
        style("ext", 11, "fillColor=#FFFFFF;align=left;verticalAlign=top;spacing=8;arcSize=2;"))
    p.text(small("Held-out real = 120 test-clean voices, clean and phone (240). Modern = 16 GPT, Gemini, Grok and "
                 "app-clone clips &#215; 2 channels, the clips the design was tuned on (in-sample). AASIST3 is a "
                 "pre-release model: Tech Coach approval needed.", "#7B3FB5", 11), 1060, 478, 305, 112, valign="top")

    # C: the voiceprint
    p.box("C &#183; Voiceprint: NVIDIA TitaNet-Large", 1410, 100, 560, 500,
          group_style(stroke="#1A73E8", fill="#F6F9FE", font="#1A73E8"))
    c1 = p.box("<b>Enrollment, once, with consent</b><br>" + small("one recording of the holder (10-30 s in our tests)"), 1440,
               145, 230, 62, style("human", 12))
    c2 = p.box("<b>TitaNet-Large</b><br>" + small("192-number voiceprint, stored encrypted"), 1440, 240, 230, 62, ml)
    c3 = p.box("<b>Caller speech</b><br>" + small(f"only if spoof &lt; {P.AI_VOICE_AT:.0%}"), 1710, 145, 230, 62,
               style("threat", 12))
    c4 = p.box("<b>TitaNet-Large</b><br>" + small("the caller's voiceprint"), 1710, 240, 230, 62, ml)
    c5 = p.box("<b>Cosine similarity</b>", 1575, 340, 230, 44, rules)
    c6 = p.box(f"<b>&#8805; {P.MATCH_AT:.2f} MATCH &#183; {P.NOT_HOLDER_AT:.2f}-{P.MATCH_AT:.2f} WEAK &#183; "
               f"&#8804; {P.NOT_HOLDER_AT:.2f} NOT_HOLDER</b><br>" + small("shield/policy.py"), 1440, 418, 500, 56, rules)
    p.edge(c1, c2)
    p.edge(c3, c4)
    p.edge(c2, c5, exit=(0.5, 1), entry=(0.25, 0))
    p.edge(c4, c5, exit=(0.5, 1), entry=(0.75, 0))
    p.edge(c5, c6)
    p.text(small("Set on dev-clean: same speaker &#8805; 0.74 (0.72 phone), other speakers &#8804; 0.51 (0.62 phone). "
                 "Held-out test-clean, phone: equal error rate 0.7 %; 0 of 2,280 same-gender impostor pairs accepted "
                 "(closest 0.64); 2 of 120 genuine clips below 0.70 get one identity question. A clone can match "
                 "(97 % of clones did), which is why the synthetic check runs first.", "#1A73E8", 11),
           1440, 490, 510, 100, valign="top")

    # the tuning table
    tune = [
        ["Spectra-AASIST probability", "logit &#8594; probability mapping", "p = sigmoid(&#8722;1.140625 &#8722; mean "
         "logit); 0.5 = model card line; revision pinned", "model card", "0 of 120 real flagged, 82 of 82 fakes",
         "vshield/detectors.py"],
        ["Synthetic-voice line (Calibrator)", "0.05 to 0.95 in 0.05 steps: the lowest line with &#8804; 1 % of real "
         "voices flagged", "0.5 kept (0.4 proposed: no gain)", "dev-clean real", "0 % flagged, every known generator "
         "caught", "shield_agents/learning.py (8-agent tag)"],
        ["Policy bands", "an unsure band above the detector's line, so a borderline voice is heard again, not "
         "escalated", f"AI_VOICE_AT {P.AI_VOICE_AT}, UNSURE_AT {P.UNSURE_AT}, MIN_SPEECH {P.MIN_SPEECH_SECONDS:.0f} s",
         "7 demo calls &#215; 3 IVR paths", "21 of 21 same action; 657 replay steps match the table",
         "agentic/shield/policy.py"],
        ["Voiceprint lines", "same- vs other-speaker score ranges, clean and phone line",
         f"MATCH_AT {P.MATCH_AT}, NOT_HOLDER_AT {P.NOT_HOLDER_AT}", "dev-clean (same &#8805; 0.72, other &#8804; 0.62 "
         "on the phone)", "EER 0.7 %, 0 of 2,280 impostors, 2 of 120 genuine below 0.70", "scripts/evaluate.py"],
        ["Ensemble: how windows combine", "10 ways: mean, worst, 2nd-worst per model; worst of both; mean of both; "
         "per-window average (worst, mean)", "worst window, either model (the published design)", "dev-clean, "
         "test-clean, 16 modern clips", "worst window and 'either model' add the most phone false alarms",
         "svp/jegan_sweep.py"],
        ["Ensemble: the line", "0, &#8722;0.5, &#8722;1.0, &#8722;1.14, &#8722;1.5, &#8722;2.0; then fixed at 0, 1, 2, "
         "5 % of dev real voices flagged", "&#8722;3.54 (0 %) safe; &#8722;2.50 (1 %); 0 published",
         "dev-clean real (240)", "at 0: 19 of 120 real phone clips flagged; at &#8722;3.54: 0 of 240", "svp/jegan_tradeoff.py"],
        ["Ensemble: windows", "ported exactly: 4.04 s windows, 2.02 s hop, RMS gate, pre-emphasis after the gate",
         "as published", "-", "reproduced the team's sheet; one real clip sits on the line", "svp/jegan_ensemble_check.py"],
        ["Few-shot head", "frozen XLS-R 300M, layers 4-8 averaged; mean + std per 4 s window (&#8804; 12); standard "
         "scaler + logistic regression", "C = 0.05 (strong regularisation), balanced classes", "dev-clean (200 real "
         "+ fakes) + our AI voices", "unseen tools 97 of 98; false alarms 5-8 of 120 + 1-2 of our 4",
         "svp/fewshot_check.py"],
        ["Live replay", "when to decide", "first decision at 4 s, every 2 s after, up to 45 s", "-",
         "103 voices; final within 2 points of the Evidence page but one", "svp/voice_timeline.py"],
        ["Product fusion (Streamlit)", "weighted log-odds of 7 signals", "GAIN 1.4, BIAS &#8722;0.2, confidence "
         "&#931;w/3.5; bands 40 / 80 (raised from 75)", "7 calls", "7 verified outcomes (pytest)", "vshield/fusion.py"],
    ]
    p.box(table_html("Hyper-parameter tuning: set on dev-clean, measured on held-out test-clean, through the phone line",
                     ["Parameter", "What we searched", "Chosen", "Set on", "Held-out result", "Code"], tune,
                     ["13%", "25%", "20%", "12%", "18%", "12%"]),
          30, 625, 1940, 320, style("ext", 11, "fillColor=#FFFFFF;align=left;verticalAlign=top;spacing=10;arcSize=1;"))

    # the learning loops (LY = their top)
    LY = 970
    p.box("Loop 1 &#183; Synthetic voice: few-shot detector (tested 7 Dec 2026, not shipped)", 30, LY, 940, 360,
          group_style(stroke="#B26A00", fill="#FFFBF5", font="#B26A00"))
    steps = [("<b>New AI voices</b><br>" + small("red team, fraud cases, new tool releases"), style("threat", 11)),
             ("<b>Label, group by voice</b><br>" + small("a voice is never in train and test"), rules),
             ("<b>Frozen XLS-R 300M</b><br>" + small("features per 4 s window, phone line"), ml),
             ("<b>Train a small head</b><br>" + small("logistic regression, seconds"), ml),
             ("<b>Test</b><br>" + small("leave one tool out; 5 folds by voice; held-out real voices"), rules),
             ("<b>Gate</b><br>" + small("&#8804; 1 % real flagged &#183; no regression &#183; 7 use cases &#183; "
                                        "Tech Coach"), style("rules", 11, f"strokeColor={RED};")),
             ("<b>Shadow, then promote</b><br>" + small("Cloud Deploy: shadow &#8594; 5 % &#8594; 100 %"),
              style("work", 11))]
    ids = []
    for i, (label, st) in enumerate(steps):
        row, col = divmod(i, 4)
        x = 50 + col * 230 if row == 0 else 50 + (3 - col) * 230
        ids.append(p.box(label, x, LY + 40 + row * 110, 200, 72, st))
        if i:
            p.edge(ids[-2], ids[-1])
    p.edge(ids[-1], ids[0], "next new tool", st=DASHED, exit=(0.5, 1), entry=(0.5, 1),
           pts=[(380, LY + 236), (150, LY + 236)])
    p.box(f'<b>Result:</b> caught 97 of 98 voices from tools it never saw (98 of 98 from tools it had seen). '
          f'<b><font color="{RED}">But</font></b> it flagged 5-8 of 120 held-out real readers and 1-2 of our 4 real '
          "recordings (the human conversation scored 0.996): <b>the gate fails, not shipped.</b> Missing: real "
          "conversational phone audio. Next: 30-50 consented phone calls as the real-voice set, then re-run.",
          50, LY + 262, 910, 80, style("ext", 11, "fillColor=#FFFFFF;align=left;spacingLeft=10;"))

    # loop 2: voiceprint one-shot (left column down, right column up)
    p.box("Loop 2 &#183; Voiceprint: one-shot enrollment, lines re-checked", 1000, LY, 470, 360,
          group_style(stroke="#1A73E8", fill="#F6F9FE", font="#1A73E8"))
    v = chain(1020, LY + 40, 200, [
        ("<b>Enroll once</b><br>" + small("with consent; no retraining"), style("human", 11)),
        ("<b>Verify every call</b><br>" + small("cosine vs the voiceprint"), ml),
        ("<b>Outcomes</b><br>" + small("verified, push answered, fraud case"), rules),
    ], h=62, gap=40)
    apply_ = p.box("<b>Apply</b><br>" + small("new lines; refresh the voiceprint from clean, human, verified audio "
                                              "(proposed)"), 1250, LY + 40, 200, 62, style("rules", 11, "dashed=1;"))
    sign = p.box("<b>Sign-off</b><br>" + small("model-risk owner"), 1250, LY + 142, 200, 62, style("human", 11))
    cal = p.box("<b>Calibrator</b><br>" + small("re-check 0.70 / 0.55 on new genuine and impostor pairs"), 1250,
                LY + 244, 200, 62, rules)
    p.edge(v[2], cal, exit=(1, 0.5), entry=(0, 0.5))
    p.edge(cal, sign)
    p.edge(sign, apply_)
    p.edge(apply_, v[1], "next calls", st=DASHED, exit=(0, 0.5), entry=(1, 0.5), pts=[(1235, LY + 71),
                                                                                       (1235, LY + 173)])
    p.text(small("Never refresh from a flagged or unsure call: that would let a clone poison the voiceprint.",
                 "#1A73E8", 11), 1020, LY + 318, 440, 36, valign="top")

    # loop 3: weekly governance
    p.box("Loop 3 &#183; Every week (built: tag agentic-8-agent-snapshot)", 1500, LY, 470, 360,
          group_style(stroke=RED, fill="#FFF7F7", font=RED))
    chain(1520, LY + 40, 430, [
        ("<b>Outcome Collector</b> " + small("labels each decision with what happened"), rules),
        ("<b>Calibrator</b> " + small("lines within the 1 % false-alarm budget"), rules),
        ("<b>Red Team</b> " + small("catch rate per tool; known gaps"), rules),
        ("<b>Model Steward</b> " + small("champion vs challenger, held-out only"), rules),
        ("<b>Sign-off</b> " + small("people approve; nothing changes by itself"), style("human", 11)),
    ], h=38, gap=18)
    p.text(small("Today's decision: keep the champion; the ensemble runs in shadow.", RED, 11), 1520, LY + 320, 430, 30)

    p.legend(30, LY + 380, ["ml", "rules", "human", "threat", "work", "ext"], cols=6)
    p.principle(LY + 474)
    return p


PAGES = [page_flow, page_lld, page_gke, page_models]


def main() -> None:
    pages = [f() for f in PAGES]
    xml = ('<?xml version="1.0" encoding="UTF-8"?>\n<mxfile host="drawio" agent="shield drawio_gen.py" version="24.7.0">'
           + "".join(pg.xml() for pg in pages) + "</mxfile>\n")
    OUT.write_text(xml)
    print(f"wrote {OUT.relative_to(REPO)} ({len(pages)} pages)")


if __name__ == "__main__":
    main()
